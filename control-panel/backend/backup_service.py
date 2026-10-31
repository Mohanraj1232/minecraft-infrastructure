import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from datetime import datetime, timezone

from auth import settings
from minecraft_controller import MinecraftController, controller

try:
    import oci

    _signer = oci.auth.signers.InstancePrincipalsSecurityTokenSigner()
    _oci_client = oci.object_storage.ObjectStorageClient(
        config={}, signer=_signer
    )
except Exception:
    try:
        import oci

        _config = oci.config.from_file()
        _oci_client = oci.object_storage.ObjectStorageClient(_config)
    except Exception:
        _oci_client = None


class BackupService:
    def __init__(self, mc_controller: MinecraftController) -> None:
        self._controller = mc_controller
        self._lock = asyncio.Lock()
        self._status: dict = {
            "running": False,
            "phase": "",
            "progress": 0,
            "last_result": None,
            "error": None,
        }

    def _set_phase(self, phase: str, progress: int) -> None:
        self._status["phase"] = phase
        self._status["progress"] = progress

    @staticmethod
    def _create_archive(data_dir: str, output_path: str) -> None:
        with tarfile.open(output_path, "w:gz") as tar:
            tar.add(data_dir, arcname="data")

    @staticmethod
    def _compute_sha256(file_path: str) -> str:
        sha = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha.update(chunk)
        return sha.hexdigest()

    @staticmethod
    def _upload_object(
        object_name: str, file_path: str, content_type: str = "application/gzip"
    ) -> None:
        if _oci_client is None:
            raise RuntimeError("OCI client not configured")
        namespace = _oci_client.get_namespace().data
        with open(file_path, "rb") as f:
            _oci_client.put_object(
                namespace_name=namespace,
                bucket_name=settings.OCI_BUCKET,
                object_name=object_name,
                put_object_body=f,
                content_type=content_type,
            )

    @staticmethod
    def _upload_bytes(
        object_name: str, data: bytes, content_type: str = "application/json"
    ) -> None:
        if _oci_client is None:
            raise RuntimeError("OCI client not configured")
        namespace = _oci_client.get_namespace().data
        _oci_client.put_object(
            namespace_name=namespace,
            bucket_name=settings.OCI_BUCKET,
            object_name=object_name,
            put_object_body=data,
            content_type=content_type,
        )

    @staticmethod
    def _download_object(object_name: str, local_path: str) -> None:
        if _oci_client is None:
            raise RuntimeError("OCI client not configured")
        namespace = _oci_client.get_namespace().data
        response = _oci_client.get_object(
            namespace_name=namespace,
            bucket_name=settings.OCI_BUCKET,
            object_name=object_name,
        )
        with open(local_path, "wb") as f:
            for chunk in response.data.raw.stream(8192):
                f.write(chunk)

    @staticmethod
    def _list_objects(prefix: str) -> list[dict]:
        if _oci_client is None:
            return []
        namespace = _oci_client.get_namespace().data
        objects: list[dict] = []
        next_start = None
        while True:
            response = _oci_client.list_objects(
                namespace_name=namespace,
                bucket_name=settings.OCI_BUCKET,
                prefix=prefix,
                fields="name,size,timeCreated",
                start=next_start,
            )
            for obj in response.data.objects:
                if obj.name.endswith(".tar.gz"):
                    objects.append(
                        {
                            "name": obj.name,
                            "size": obj.size,
                            "time_created": str(obj.time_created),
                        }
                    )
            next_start = response.data.next_start_with
            if not next_start:
                break
        return sorted(objects, key=lambda o: o["time_created"], reverse=True)

    @staticmethod
    def _delete_object(object_name: str) -> None:
        if _oci_client is None:
            raise RuntimeError("OCI client not configured")
        namespace = _oci_client.get_namespace().data
        _oci_client.delete_object(
            namespace_name=namespace,
            bucket_name=settings.OCI_BUCKET,
            object_name=object_name,
        )

    def _update_manifest(self, backup_info: dict) -> None:
        manifest = json.dumps(backup_info, indent=2).encode()
        self._upload_bytes("manifests/latest.json", manifest)

    def _apply_retention(self, keep: int = 7) -> list[str]:
        objects = self._list_objects("daily/")
        deleted: list[str] = []
        if len(objects) <= keep:
            return deleted
        to_remove = objects[keep:]
        for obj in to_remove:
            self._delete_object(obj["name"])
            sha_name = obj["name"] + ".sha256"
            try:
                self._delete_object(sha_name)
            except Exception:
                pass
            deleted.append(obj["name"])
        return deleted

    @staticmethod
    def _save_world() -> None:
        subprocess.run(
            ["docker", "exec", "minecraft", "rcon-cli", "save-all"],
            capture_output=True,
            timeout=30,
        )

    async def run_backup(self) -> dict:
        if self._lock.locked():
            return {"success": False, "error": "Backup already in progress"}

        async with self._lock:
            self._status["running"] = True
            self._status["error"] = None
            was_running = False
            archive_path = None

            try:
                status = await self._controller.get_status()
                was_running = status.get("running", False)

                if was_running:
                    self._set_phase("Saving world", 5)
                    try:
                        await asyncio.to_thread(self._save_world)
                        await asyncio.sleep(5)
                    except Exception:
                        pass

                    self._set_phase("Stopping server", 15)
                    await self._controller.stop()

                self._set_phase("Creating archive", 25)
                now = datetime.now(timezone.utc)
                timestamp = now.strftime("%Y%m%d-%H%M%S")
                date_path = now.strftime("%Y/%m/%d")
                archive_name = f"minecraft-{timestamp}.tar.gz"

                os.makedirs(settings.LOCAL_BACKUP_DIR, exist_ok=True)
                archive_path = os.path.join(
                    settings.LOCAL_BACKUP_DIR, archive_name
                )
                await asyncio.to_thread(
                    self._create_archive,
                    settings.MINECRAFT_DATA_DIR,
                    archive_path,
                )

                self._set_phase("Computing checksum", 45)
                checksum = await asyncio.to_thread(
                    self._compute_sha256, archive_path
                )

                archive_size = os.path.getsize(archive_path)
                object_name = f"daily/{date_path}/{archive_name}"

                self._set_phase("Uploading to OCI", 55)
                await asyncio.to_thread(
                    self._upload_object, object_name, archive_path
                )

                self._set_phase("Uploading checksum", 70)
                sha_path = archive_path + ".sha256"
                with open(sha_path, "w") as f:
                    f.write(f"{checksum}  {archive_name}\n")
                await asyncio.to_thread(
                    self._upload_object,
                    object_name + ".sha256",
                    sha_path,
                    "text/plain",
                )

                self._set_phase("Updating manifest", 80)
                backup_info = {
                    "object_name": object_name,
                    "archive_name": archive_name,
                    "checksum": checksum,
                    "size": archive_size,
                    "timestamp": now.isoformat(),
                }
                await asyncio.to_thread(self._update_manifest, backup_info)

                self._set_phase("Applying retention", 90)
                deleted = await asyncio.to_thread(self._apply_retention)

                result = {
                    "success": True,
                    "object_name": object_name,
                    "checksum": checksum,
                    "size": archive_size,
                    "timestamp": now.isoformat(),
                    "deleted_old": deleted,
                }
                self._status["last_result"] = result
                self._set_phase("Complete", 100)
                return result

            except Exception as exc:
                self._status["error"] = str(exc)
                return {"success": False, "error": str(exc)}

            finally:
                if was_running:
                    current = await self._controller.get_status()
                    if not current.get("running", False):
                        try:
                            await self._controller.start()
                        except Exception:
                            pass

                if archive_path and os.path.exists(archive_path):
                    os.remove(archive_path)
                sha_cleanup = (archive_path or "") + ".sha256"
                if os.path.exists(sha_cleanup):
                    os.remove(sha_cleanup)

                self._status["running"] = False

    async def get_status(self) -> dict:
        return dict(self._status)

    async def list_backups(self) -> list[dict]:
        return await asyncio.to_thread(self._list_objects, "daily/")

    async def restore_backup(self, object_name: str) -> dict:
        if self._lock.locked():
            return {"success": False, "error": "Operation in progress"}

        async with self._lock:
            self._status["running"] = True
            self._status["error"] = None
            was_running = False

            try:
                status = await self._controller.get_status()
                was_running = status.get("running", False)

                self._set_phase("Downloading backup", 10)
                os.makedirs(settings.LOCAL_BACKUP_DIR, exist_ok=True)
                local_archive = os.path.join(
                    settings.LOCAL_BACKUP_DIR,
                    os.path.basename(object_name),
                )
                await asyncio.to_thread(
                    self._download_object, object_name, local_archive
                )

                self._set_phase("Downloading checksum", 25)
                local_sha = local_archive + ".sha256"
                try:
                    await asyncio.to_thread(
                        self._download_object,
                        object_name + ".sha256",
                        local_sha,
                    )
                    with open(local_sha) as f:
                        expected = f.read().strip().split()[0]
                    actual = await asyncio.to_thread(
                        self._compute_sha256, local_archive
                    )
                    if expected != actual:
                        return {
                            "success": False,
                            "error": "Checksum mismatch",
                        }
                except Exception:
                    pass

                if was_running:
                    self._set_phase("Stopping server", 40)
                    await self._controller.stop()

                self._set_phase("Backing up current data", 50)
                data_dir = settings.MINECRAFT_DATA_DIR
                if os.path.exists(data_dir):
                    backup_name = (
                        data_dir
                        + ".pre-restore."
                        + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
                    )
                    shutil.move(data_dir, backup_name)

                self._set_phase("Extracting archive", 65)
                os.makedirs(data_dir, exist_ok=True)
                parent_dir = os.path.dirname(data_dir)
                await asyncio.to_thread(
                    self._extract_archive, local_archive, parent_dir
                )

                self._set_phase("Starting server", 85)
                if was_running:
                    await self._controller.start()

                self._set_phase("Complete", 100)
                result = {
                    "success": True,
                    "restored": object_name,
                }
                self._status["last_result"] = result
                return result

            except Exception as exc:
                self._status["error"] = str(exc)
                if was_running:
                    try:
                        await self._controller.start()
                    except Exception:
                        pass
                return {"success": False, "error": str(exc)}

            finally:
                self._status["running"] = False

    @staticmethod
    def _extract_archive(archive_path: str, dest_dir: str) -> None:
        with tarfile.open(archive_path, "r:gz") as tar:
            tar.extractall(path=dest_dir)

    async def delete_backup(self, object_name: str) -> dict:
        backups = await self.list_backups()
        if len(backups) <= 1:
            return {
                "success": False,
                "error": "Cannot delete the last remaining backup",
            }

        try:
            await asyncio.to_thread(self._delete_object, object_name)
            try:
                await asyncio.to_thread(
                    self._delete_object, object_name + ".sha256"
                )
            except Exception:
                pass
            return {"success": True, "deleted": object_name}
        except Exception as exc:
            return {"success": False, "error": str(exc)}


backup_service = BackupService(controller)
