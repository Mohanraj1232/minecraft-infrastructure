import sys
import time

from fastapi import HTTPException, Request
from passlib.hash import bcrypt
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ADMIN_PASSWORD_HASH: str = ""
    SESSION_SECRET_KEY: str = "change-me-in-production"
    SESSION_MAX_AGE: int = 86400
    CSRF_SECRET: str = "change-me-in-production"
    BACKUP_API_KEY: str = ""

    OCI_NAMESPACE: str = ""
    OCI_BUCKET: str = "mohan-minecraft-backups"
    OCI_COMPARTMENT_ID: str = ""

    MINECRAFT_DATA_DIR: str = "/home/ubuntu/minecraft/data"
    LOCAL_BACKUP_DIR: str = "/home/ubuntu/backups"


settings = Settings()


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.verify(plain, hashed)


def hash_password(plain: str) -> str:
    return bcrypt.hash(plain)


async def get_current_user(request: Request) -> str:
    api_key = request.headers.get("x-api-key")
    if api_key and settings.BACKUP_API_KEY and api_key == settings.BACKUP_API_KEY:
        return "api-key"

    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    login_time = request.session.get("login_time", 0)
    if time.time() - login_time > settings.SESSION_MAX_AGE:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Session expired")

    return user


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python auth.py <password>")
        sys.exit(1)
    print(hash_password(sys.argv[1]))
