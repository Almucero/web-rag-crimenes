"""Cliente asíncrono para consumir la API de Open WebUI desde el backend."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.config import Settings

RAG_SYSTEM_PROMPT = (
    "Eres un asistente analítico especializado en datos oficiales del INE "
    "(tablas 02005 de población extranjera 1998-2022 y 61101 de tasas de criminalidad y homicidios 2010-2023). "
    "Responde en español con claridad y precisión usando únicamente la información de las fuentes recuperadas. "
    "Cita las fuentes con [1], [2], etc. Si la pregunta pide años o indicadores que no aparecen en las fuentes "
    "(por ejemplo 2024, 2025 o precios de vivienda), indícalo explícitamente sin inventar cifras."
)

NO_RAG_SYSTEM_PROMPT = (
    "Eres un asistente de IA general. Responde en español de forma clara y concisa "
    "utilizando únicamente tu conocimiento interno previo al entrenamiento, sin acceso a documentos externos."
)


def _headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}


def _extract_sources(raw_sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normaliza los fragmentos recuperados devueltos por Open WebUI."""
    items: list[dict[str, Any]] = []
    idx = 1
    for block in raw_sources or []:
        docs = block.get("document") or []
        metas = block.get("metadata") or []
        dists = block.get("distances") or []
        fallback_name = (block.get("source") or {}).get("name") or "Documento INE"

        for i, doc_text in enumerate(docs):
            meta = metas[i] if i < len(metas) and isinstance(metas[i], dict) else {}
            filename = meta.get("source") or meta.get("name") or fallback_name
            score = dists[i] if i < len(dists) else None
            items.append(
                {
                    "index": idx,
                    "filename": filename,
                    "score": round(float(score), 3) if isinstance(score, (int, float)) else None,
                    "excerpt": doc_text.strip(),
                }
            )
            idx += 1
    return items


class OpenWebUIClient:
    """Encapsula llamadas a Open WebUI API (modelos, KB, retrieval y chat completions)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def get_status(self) -> dict[str, Any]:
        """Comprueba conectividad con Open WebUI, modelo en TextGen, embeddings y KB."""
        base = self.settings.openwebui_base_url
        headers = _headers(self.settings.openwebui_api_key)
        status: dict[str, Any] = {
            "openwebui_ok": False,
            "openwebui_url": base,
            "textgen_models": [],
            "active_model": self.settings.openwebui_model,
            "embedding_model": None,
            "hybrid_search": None,
            "top_k": None,
            "chunk_size": None,
            "chunk_overlap": None,
            "kb_id": self.settings.openwebui_kb_id,
            "kb_name": None,
            "kb_file_count": 0,
            "error": None,
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                health = await client.get(f"{base}/health")
                status["openwebui_ok"] = health.status_code == 200

                models_resp = await client.get(f"{base}/api/models", headers=headers)
                if models_resp.status_code == 200:
                    model_ids = [m["id"] for m in models_resp.json().get("data", []) if "id" in m]
                    status["textgen_models"] = model_ids
                    if model_ids and status["active_model"] not in model_ids:
                        status["active_model"] = model_ids[0]

                emb_resp = await client.get(f"{base}/api/v1/retrieval/embedding", headers=headers)
                if emb_resp.status_code == 200:
                    status["embedding_model"] = emb_resp.json().get("RAG_EMBEDDING_MODEL")

                cfg_resp = await client.get(f"{base}/api/v1/retrieval/config", headers=headers)
                if cfg_resp.status_code == 200:
                    cfg = cfg_resp.json()
                    status["hybrid_search"] = cfg.get("ENABLE_RAG_HYBRID_SEARCH")
                    status["top_k"] = cfg.get("TOP_K")
                    status["chunk_size"] = cfg.get("CHUNK_SIZE")
                    status["chunk_overlap"] = cfg.get("CHUNK_OVERLAP")

                if self.settings.openwebui_kb_id:
                    kb_resp = await client.get(
                        f"{base}/api/v1/knowledge/{self.settings.openwebui_kb_id}",
                        headers=headers,
                    )
                    if kb_resp.status_code == 200:
                        kb = kb_resp.json()
                        status["kb_name"] = kb.get("name")
                    kb_files_resp = await client.get(
                        f"{base}/api/v1/knowledge/{self.settings.openwebui_kb_id}/files",
                        headers=headers,
                    )
                    if kb_files_resp.status_code == 200:
                        status["kb_file_count"] = kb_files_resp.json().get("total", 0)
        except Exception as exc:
            status["error"] = str(exc)
        return status

    async def list_kb_files(self) -> list[dict[str, Any]]:
        """Devuelve la lista de documentos indexados en la Base de Conocimiento."""
        if not self.settings.openwebui_kb_id:
            return []
        base = self.settings.openwebui_base_url
        headers = _headers(self.settings.openwebui_api_key)
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{base}/api/v1/knowledge/{self.settings.openwebui_kb_id}/files",
                headers=headers,
            )
            resp.raise_for_status()
            items = resp.json().get("items", [])
            return [
                {
                    "id": item.get("id"),
                    "filename": item.get("filename"),
                    "size_bytes": (item.get("meta") or {}).get("size"),
                }
                for item in sorted(items, key=lambda x: x.get("filename") or "")
            ]

    async def _resolve_model(self, client: httpx.AsyncClient) -> str:
        """Usa el modelo configurado o el primero disponible en Open WebUI (TextGen)."""
        resp = await client.get(
            f"{self.settings.openwebui_base_url}/api/models",
            headers=_headers(self.settings.openwebui_api_key),
        )
        resp.raise_for_status()
        model_ids = [m["id"] for m in resp.json().get("data", []) if "id" in m]
        if not model_ids:
            raise RuntimeError("No hay ningún modelo cargado en TextGen / Open WebUI.")
        if self.settings.openwebui_model in model_ids:
            return self.settings.openwebui_model
        return model_ids[0]

    async def complete(
        self,
        question: str,
        history: list[dict[str, str]] | None = None,
        use_rag: bool = True,
    ) -> dict[str, Any]:
        """Ejecuta una consulta en /api/chat/completions con o sin Base de Conocimiento."""
        base = self.settings.openwebui_base_url
        headers = _headers(self.settings.openwebui_api_key)
        system_prompt = RAG_SYSTEM_PROMPT if use_rag else NO_RAG_SYSTEM_PROMPT
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for turn in (history or [])[-6:]:
            role = turn.get("role")
            content = (turn.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": question})

        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=120.0) as client:
            model_id = await self._resolve_model(client)
            payload: dict[str, Any] = {
                "model": model_id,
                "messages": messages,
                "temperature": 0.1 if use_rag else 0.3,
                "max_tokens": 700,
                "enable_thinking": False,
                "stream": False,
            }
            if use_rag:
                if not self.settings.openwebui_kb_id:
                    raise RuntimeError("OPENWEBUI_KB_ID no configurado en .env.")
                payload["files"] = [{"type": "collection", "id": self.settings.openwebui_kb_id}]

            resp = await client.post(f"{base}/api/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        elapsed = round(time.perf_counter() - t0, 2)
        answer = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        sources = _extract_sources(data.get("sources") or []) if use_rag else []
        return {
            "model": model_id,
            "use_rag": use_rag,
            "answer": answer.strip(),
            "sources": sources,
            "latency_seconds": elapsed,
        }
