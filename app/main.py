"""Backend FastAPI del Observatorio INE con RAG integrado vía Open WebUI API."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import get_settings
from app.openwebui_client import OpenWebUIClient
from app.stats_summary import get_dataset_overview

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="Observatorio INE RAG · Open WebUI + TextGen",
    version="1.0.0",
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    mode: Literal["rag", "no_rag", "compare"] = "rag"
    history: list[ChatTurn] = Field(default_factory=list)


def _client() -> OpenWebUIClient:
    return OpenWebUIClient(get_settings())


@app.get("/")
async def serve_index() -> FileResponse:
    """Sirve la interfaz web principal."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health() -> dict:
    """Devuelve el estado de Open WebUI, TextGen, embeddings y Base de Conocimiento."""
    return await _client().get_status()


@app.get("/api/overview")
async def overview() -> dict:
    """Devuelve métricas resumen deterministas de los CSV del INE y preguntas de ejemplo."""
    return get_dataset_overview()


@app.get("/api/knowledge/files")
async def knowledge_files() -> dict:
    """Lista los documentos indexados en Open WebUI para el visor de transparencia."""
    try:
        client = _client()
        status = await client.get_status()
        files = await client.list_kb_files()
        return {"status": status, "files": files}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Error consultando Open WebUI: {exc}") from exc


@app.post("/api/chat")
async def chat(payload: ChatRequest) -> dict:
    """Ejecuta consulta RAG, Sin RAG o comparativa lado a lado usando la API de Open WebUI."""
    client = _client()
    history = [turn.model_dump() for turn in payload.history]
    try:
        if payload.mode == "compare":
            rag_res = await client.complete(payload.question, history=[], use_rag=True)
            no_rag_res = await client.complete(payload.question, history=[], use_rag=False)
            return {"mode": "compare", "rag": rag_res, "no_rag": no_rag_res}

        use_rag = payload.mode == "rag"
        res = await client.complete(payload.question, history=history, use_rag=use_rag)
        return {"mode": payload.mode, "result": res}
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Open WebUI devolvió HTTP {exc.response.status_code}: {exc.response.text[:300]}",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
