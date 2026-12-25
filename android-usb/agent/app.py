import json
from pathlib import Path
from typing import Any, Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent import AgentConfig, run_agent_stream
from tools import WORKSPACE_DIR

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
CONFIG_FILE = BASE_DIR / "config.json"

app = FastAPI(title="Glimmer 1.5 Uncensored Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# In-memory session histories keyed by session_id
SESSIONS: dict[str, list[dict[str, Any]]] = {}


def load_config() -> AgentConfig:
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            return AgentConfig(**data)
        except Exception:
            pass
    return AgentConfig()


def save_config(cfg: AgentConfig) -> None:
    CONFIG_FILE.write_text(cfg.model_dump_json(indent=2), encoding="utf-8")


class ChatRequest(BaseModel):
    session_id: str = "default"
    message: str
    image_data_url: Optional[str] = None


class ResetRequest(BaseModel):
    session_id: str = "default"


class TestConnectionRequest(BaseModel):
    base_url: str
    api_key: str = ""


@app.get("/")
async def index():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
async def health():
    return {"status": "ok", "workspace": str(WORKSPACE_DIR)}


@app.get("/api/config")
async def get_config():
    return load_config().model_dump()


@app.post("/api/config")
async def update_config(cfg: AgentConfig):
    save_config(cfg)
    return {"status": "saved", "config": cfg.model_dump()}


@app.post("/api/test-connection")
async def test_connection(req: TestConnectionRequest):
    url = req.base_url.rstrip("/") + "/models"
    headers = {}
    if req.api_key:
        headers["Authorization"] = f"Bearer {req.api_key}"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            models = [m.get("id") for m in data.get("data", []) if isinstance(m, dict) and m.get("id")]
            return {"ok": True, "models": models}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "models": []}


@app.get("/api/files")
async def api_list_files():
    items = []
    for p in sorted(WORKSPACE_DIR.rglob("*"), key=lambda x: str(x).lower()):
        if any(part.startswith(".") or part == "__pycache__" for part in p.parts):
            continue
        rel = str(p.relative_to(WORKSPACE_DIR))
        items.append(
            {
                "path": rel,
                "is_dir": p.is_dir(),
                "size": p.stat().st_size if p.is_file() else 0,
            }
        )
    return {"files": items}


@app.get("/api/file")
async def api_read_file(path: str):
    target = (WORKSPACE_DIR / path.lstrip("/")).resolve()
    ws_resolved = WORKSPACE_DIR.resolve()
    if target != ws_resolved and ws_resolved not in target.parents:
        raise HTTPException(status_code=403, detail="Access denied")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return {
        "path": path,
        "content": target.read_text(encoding="utf-8", errors="replace")[:50000],
    }


@app.post("/api/reset")
async def reset_session(req: ResetRequest):
    SESSIONS[req.session_id] = []
    return {"status": "cleared"}


@app.post("/api/chat")
async def chat_stream(req: ChatRequest):
    config = load_config()
    history = SESSIONS.setdefault(req.session_id, [])

    async def event_generator():
        async for event in run_agent_stream(
            config=config,
            history=history,
            user_text=req.message,
            image_data_url=req.image_data_url,
        ):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=7860, reload=False)
