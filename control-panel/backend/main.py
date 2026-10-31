import asyncio
import os
import time

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address
from starlette.middleware.sessions import SessionMiddleware
from starlette_csrf import CSRFMiddleware

from auth import get_current_user, settings, verify_password
from backup_service import backup_service
from minecraft_controller import controller

app = FastAPI(title="Minecraft Control Panel", docs_url=None, redoc_url=None)

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SESSION_SECRET_KEY,
    max_age=settings.SESSION_MAX_AGE,
    https_only=False,
    same_site="lax",
)

app.add_middleware(
    CSRFMiddleware,
    secret=settings.CSRF_SECRET,
    sensitive_cookies={"session"},
    cookie_samesite="lax",
    cookie_secure=False,
    header_name="x-csrftoken",
    exempt_urls=["/api/login"],
)

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


class RestoreRequest(BaseModel):
    object_name: str


@app.post("/api/login")
@limiter.limit("5/minute")
async def login(request: Request):
    form = await request.form()
    password = form.get("password", "")

    if not settings.ADMIN_PASSWORD_HASH:
        raise HTTPException(status_code=500, detail="Admin password not configured")

    if not verify_password(str(password), settings.ADMIN_PASSWORD_HASH):
        raise HTTPException(status_code=401, detail="Invalid password")

    request.session["user"] = "admin"
    request.session["login_time"] = time.time()
    return {"status": "ok"}


@app.post("/api/logout")
async def logout(request: Request, _user: str = Depends(get_current_user)):
    request.session.clear()
    return {"status": "ok"}


@app.get("/api/status")
async def server_status(_user: str = Depends(get_current_user)):
    return await controller.get_status()


@app.post("/api/start")
async def start_server(_user: str = Depends(get_current_user)):
    return await controller.start()


@app.post("/api/stop")
async def stop_server(_user: str = Depends(get_current_user)):
    return await controller.stop()


@app.post("/api/restart")
async def restart_server(_user: str = Depends(get_current_user)):
    return await controller.restart()


@app.get("/api/logs")
async def server_logs(
    lines: int = Query(default=100, ge=1, le=1000),
    _user: str = Depends(get_current_user),
):
    logs = await controller.get_logs(tail=lines)
    return {"logs": logs}


@app.post("/api/backup")
async def trigger_backup(_user: str = Depends(get_current_user)):
    status = await backup_service.get_status()
    if status["running"]:
        return JSONResponse(
            status_code=409,
            content={"status": "error", "detail": "Backup already in progress"},
        )
    asyncio.create_task(backup_service.run_backup())
    return {"status": "started"}


@app.get("/api/backup/status")
async def get_backup_status(_user: str = Depends(get_current_user)):
    return await backup_service.get_status()


@app.get("/api/backups")
async def list_backups(_user: str = Depends(get_current_user)):
    backups = await backup_service.list_backups()
    return {"backups": backups}


@app.post("/api/restore")
async def restore_backup(
    body: RestoreRequest, _user: str = Depends(get_current_user)
):
    result = await backup_service.restore_backup(body.object_name)
    if not result.get("success"):
        return JSONResponse(status_code=400, content=result)
    return result


@app.delete("/api/backups/{backup_id:path}")
async def delete_backup(
    backup_id: str, _user: str = Depends(get_current_user)
):
    result = await backup_service.delete_backup(backup_id)
    if not result.get("success"):
        return JSONResponse(status_code=400, content=result)
    return result


frontend_dir = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.isdir(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
