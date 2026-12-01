from __future__ import annotations

import hashlib
import hmac
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadSignature, SignatureExpired, TimestampSigner
from pydantic import BaseModel, Field, field_validator

from . import __version__
from .config import Settings
from .database import TaskStore
from .orchestrator_client import OrchestratorClient
from .task_queue import TaskQueue
from .workers import WORKERS, WORKER_IDS

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
SESSION_COOKIE = "cc_session"


class CreateTaskRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    prompt: str = Field(min_length=3, max_length=30_000)
    workers: list[str] = Field(min_length=1, max_length=9)

    @field_validator("workers")
    @classmethod
    def validate_workers(cls, value: list[str]) -> list[str]:
        unique = list(dict.fromkeys(value))
        unknown = [worker for worker in unique if worker not in WORKER_IDS]
        if unknown:
            raise ValueError(f"Unknown workers: {', '.join(unknown)}")
        return unique


class AppState:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.store = TaskStore(settings.tasks_db_path)
        self.client = OrchestratorClient(
            settings.orchestrator_base_url,
            settings.orchestrator_api_key,
            settings.orchestrator_timeout_seconds,
        )
        self.queue = TaskQueue(
            self.store,
            self.client,
            settings.background_workers,
        )
        self.signer = TimestampSigner(settings.session_secret or "local-insecure-secret")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    state_holder = AppState(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await state_holder.queue.start()
        yield
        await state_holder.queue.stop()

    app = FastAPI(
        title="Claude Agent Control Center",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.control_center = state_holder
    app.mount("/assets", StaticFiles(directory=STATIC_DIR), name="assets")

    def valid_session(request: Request) -> bool:
        token = request.cookies.get(SESSION_COOKIE)
        if not token:
            return False
        try:
            unsigned = state_holder.signer.unsign(
                token,
                max_age=settings.session_max_age_seconds,
            )
            return hmac.compare_digest(unsigned, b"authorized")
        except (BadSignature, SignatureExpired):
            return False

    def require_session(request: Request) -> None:
        if not valid_session(request):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
            )

    @app.get("/health")
    async def health() -> dict[str, object]:
        errors = settings.configuration_errors()
        return {
            "status": "healthy" if not errors else "configuration_required",
            "version": __version__,
            "mode": "desktop-control-center",
            "configuration_errors": errors,
        }

    @app.get("/login", response_class=FileResponse)
    async def login_page(request: Request) -> Response:
        if valid_session(request):
            return RedirectResponse("/", status_code=303)
        return FileResponse(STATIC_DIR / "login.html")

    @app.post("/login")
    async def login(password: str = Form(...)) -> Response:
        configured = settings.control_center_password
        supplied_hash = hashlib.sha256(password.encode("utf-8")).digest()
        configured_hash = hashlib.sha256(configured.encode("utf-8")).digest()
        if not configured or not hmac.compare_digest(supplied_hash, configured_hash):
            return RedirectResponse("/login?error=1", status_code=303)

        response = RedirectResponse("/", status_code=303)
        token = state_holder.signer.sign(b"authorized").decode("utf-8")
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=settings.session_max_age_seconds,
            secure=settings.cookie_secure,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response

    @app.post("/logout")
    async def logout() -> Response:
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(SESSION_COOKIE, path="/")
        return response

    @app.get("/", response_class=FileResponse)
    async def index(request: Request) -> Response:
        if not valid_session(request):
            return RedirectResponse("/login", status_code=303)
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/workers")
    async def list_workers(_: None = Depends(require_session)) -> dict[str, object]:
        return {"workers": WORKERS}

    @app.get("/api/tasks")
    async def list_tasks(
        _: None = Depends(require_session),
        task_status: str | None = Query(None, alias="status"),
        limit: int = Query(100, ge=1, le=200),
    ) -> dict[str, object]:
        allowed = {"queued", "running", "completed", "failed", "cancelled"}
        if task_status and task_status not in allowed:
            raise HTTPException(400, "Invalid status")
        return {
            "tasks": state_holder.store.list(task_status, limit),
            "counts": state_holder.store.counts(),
        }

    @app.post("/api/tasks", status_code=202)
    async def create_tasks(
        payload: CreateTaskRequest,
        _: None = Depends(require_session),
    ) -> dict[str, object]:
        tasks = state_holder.store.create_tasks(
            payload.title.strip(),
            payload.prompt.strip(),
            payload.workers,
        )
        state_holder.queue.notify()
        return {
            "batch_id": tasks[0]["batch_id"],
            "created": len(tasks),
            "tasks": tasks,
        }

    @app.get("/api/tasks/{task_id}")
    async def get_task(task_id: str, _: None = Depends(require_session)) -> dict[str, object]:
        task = state_holder.store.get(task_id)
        if task is None:
            raise HTTPException(404, "Task not found")
        return {"task": task}

    @app.post("/api/tasks/{task_id}/cancel")
    async def cancel_task(task_id: str, _: None = Depends(require_session)) -> dict[str, object]:
        if not state_holder.store.request_cancel(task_id):
            raise HTTPException(404, "Task not found")
        task = state_holder.store.get(task_id)
        return {"task": task}

    @app.get("/api/tasks/{task_id}/download")
    async def download_task(
        task_id: str,
        _: None = Depends(require_session),
        file_format: Literal["txt", "json"] = Query("txt", alias="format"),
    ) -> Response:
        task = state_holder.store.get(task_id)
        if task is None:
            raise HTTPException(404, "Task not found")
        safe_name = f"claude-result-{task_id[:8]}"
        if file_format == "json":
            content = json.dumps(task, ensure_ascii=False, indent=2)
            media_type = "application/json"
            filename = f"{safe_name}.json"
        else:
            result = task.get("result")
            result_text = json.dumps(result, ensure_ascii=False, indent=2) if result else ""
            content = (
                f"{task['title']}\nAgentas: {task['worker']}\n"
                f"BÅ«sena: {task['status']}\n\nUÅ¾duotis\n{task['prompt']}\n\n"
                f"Rezultatas\n{result_text or task.get('error_text') or 'Rezultato dar nÄra.'}\n"
            )
            media_type = "text/plain; charset=utf-8"
            filename = f"{safe_name}.txt"
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/system")
    async def system_status(_: None = Depends(require_session)) -> dict[str, object]:
        upstream = await state_holder.client.health()
        return {
            "control_center": "online",
            "orchestrator": upstream,
            "queue": state_holder.store.counts(),
        }

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> Response:
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        return PlainTextResponse(str(exc.detail), status_code=exc.status_code)

    return app


app = create_app()
