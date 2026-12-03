"""Configura embeddings/RAG en Open WebUI, crea la Base de Conocimiento del
Observatorio INE y sube todos los documentos generados en data/knowledge/.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import uuid
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT_DIR / ".env"
KNOWLEDGE_DIR = ROOT_DIR / "data" / "knowledge"

KB_NAME = "Observatorio INE: Población Extranjera y Criminalidad (España)"
KB_DESCRIPTION = (
    "Datos oficiales del INE (tablas 02005 y 61101): población extranjera por "
    "nacionalidad, sexo y CCAA (1998-2022) y tasas de criminalidad y homicidios "
    "por CCAA (2010-2023)."
)
TARGET_EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def load_env(path: Path) -> dict[str, str]:
    """Carga variables clave=valor desde un fichero .env simple."""
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def save_env_key(path: Path, key: str, value: str) -> None:
    """Actualiza o inserta una variable en .env preservando el resto."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    updated = False
    out: list[str] = []
    for line in lines:
        if line.strip().startswith(f"{key}="):
            out.append(f"{key}={value}")
            updated = True
        else:
            out.append(line)
    if not updated:
        out.append(f"{key}={value}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def api_json(base_url: str, api_key: str, method: str, path: str, payload: dict | None = None, timeout: int = 180) -> dict | list | bool:
    """Ejecuta una petición JSON autenticada contra la API de Open WebUI."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Authorization": f"Bearer {api_key}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} en {method} {path}: {body}") from exc


def upload_file(base_url: str, api_key: str, file_path: Path) -> dict:
    """Sube y procesa síncronamente un documento en Open WebUI."""
    boundary = f"----OpenWebUIBoundary{uuid.uuid4().hex}"
    mime = mimetypes.guess_type(file_path.name)[0] or "text/markdown"
    content = file_path.read_bytes()

    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    }
    url = f"{base_url}/api/v1/files/?process=true&process_in_background=false"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Error subiendo {file_path.name}: HTTP {exc.code} {err}") from exc


def ensure_rag_settings(base_url: str, api_key: str) -> None:
    """Asegura el modelo de embeddings multilingüe y parámetros RAG adecuados."""
    emb = api_json(base_url, api_key, "GET", "/api/v1/retrieval/embedding")
    if emb.get("RAG_EMBEDDING_MODEL") != TARGET_EMBEDDING_MODEL or emb.get("RAG_EMBEDDING_ENGINE") != "":
        print(f"Actualizando modelo de embeddings a {TARGET_EMBEDDING_MODEL}...")
        api_json(
            base_url,
            api_key,
            "POST",
            "/api/v1/retrieval/embedding/update",
            {
                "RAG_EMBEDDING_ENGINE": "",
                "RAG_EMBEDDING_MODEL": TARGET_EMBEDDING_MODEL,
                "RAG_EMBEDDING_BATCH_SIZE": 8,
                "ENABLE_ASYNC_EMBEDDING": True,
                "RAG_EMBEDDING_CONCURRENT_REQUESTS": 0,
            },
            timeout=300,
        )
    else:
        print(f"Modelo de embeddings ya configurado: {TARGET_EMBEDDING_MODEL}")

    print("Actualizando configuración de chunking, Top-K y búsqueda híbrida...")
    api_json(
        base_url,
        api_key,
        "POST",
        "/api/v1/retrieval/config/update",
        {
            "TOP_K": 8,
            "TOP_K_RERANKER": 8,
            "ENABLE_RAG_HYBRID_SEARCH": True,
            "HYBRID_BM25_WEIGHT": 0.65,
            "ENABLE_MARKDOWN_HEADER_TEXT_SPLITTER": True,
            "CHUNK_SIZE": 1800,
            "CHUNK_OVERLAP": 200,
            "RAG_FULL_CONTEXT": False,
        },
    )

    # Evita que generate_queries lance un turno extra de razonamiento largo en TextGen.
    task_cfg = api_json(base_url, api_key, "GET", "/api/v1/tasks/config")
    task_cfg["ENABLE_RETRIEVAL_QUERY_GENERATION"] = False
    task_cfg["TASK_MODEL_PARAMS"] = {"enable_thinking": False}
    api_json(base_url, api_key, "POST", "/api/v1/tasks/config/update", task_cfg)


def ensure_knowledge_base(base_url: str, api_key: str) -> str:
    """Obtiene o crea la Base de Conocimiento del Observatorio INE."""
    existing = api_json(base_url, api_key, "GET", "/api/v1/knowledge/")
    for item in existing.get("items", []):
        if item.get("name") == KB_NAME:
            print(f"Reutilizando Base de Conocimiento existente: {item['id']}")
            return item["id"]

    created = api_json(
        base_url,
        api_key,
        "POST",
        "/api/v1/knowledge/create",
        {"name": KB_NAME, "description": KB_DESCRIPTION, "access_grants": []},
    )
    kb_id = created["id"]
    print(f"Base de Conocimiento creada: {kb_id}")
    return kb_id


def sync_files(base_url: str, api_key: str, kb_id: str) -> None:
    """Sube y vincula los documentos Markdown que falten en la KB."""
    current = api_json(base_url, api_key, "GET", f"/api/v1/knowledge/{kb_id}/files")
    existing_names = {f.get("filename") for f in current.get("items", [])}

    docs = sorted(KNOWLEDGE_DIR.glob("*.md"))
    if not docs:
        raise SystemExit(f"No hay archivos .md en {KNOWLEDGE_DIR}. Ejecuta primero prepare_knowledge.py.")

    for doc in docs:
        if doc.name in existing_names:
            print(f"  [OK ya indexado] {doc.name}")
            continue
        uploaded = upload_file(base_url, api_key, doc)
        file_id = uploaded["id"]
        api_json(base_url, api_key, "POST", f"/api/v1/knowledge/{kb_id}/file/add", {"file_id": file_id})
        print(f"  [Indexado] {doc.name} -> {file_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sincroniza el corpus RAG con Open WebUI.")
    parser.add_argument("--reset", action="store_true", help="Reinicia y reindexa todos los ficheros de la KB.")
    args = parser.parse_args()

    env = load_env(ENV_PATH)
    base_url = os.getenv("OPENWEBUI_BASE_URL") or env.get("OPENWEBUI_BASE_URL") or "http://127.0.0.1:3000"
    api_key = os.getenv("OPENWEBUI_API_KEY") or env.get("OPENWEBUI_API_KEY")
    if not api_key:
        raise SystemExit("Falta OPENWEBUI_API_KEY en .env o entorno.")

    base_url = base_url.rstrip("/")
    ensure_rag_settings(base_url, api_key)
    kb_id = ensure_knowledge_base(base_url, api_key)
    if args.reset:
        print(f"Reiniciando Base de Conocimiento {kb_id}...")
        api_json(base_url, api_key, "POST", f"/api/v1/knowledge/{kb_id}/reset")
    sync_files(base_url, api_key, kb_id)
    save_env_key(ENV_PATH, "OPENWEBUI_KB_ID", kb_id)
    print(f"Listo. OPENWEBUI_KB_ID={kb_id} guardado en .env")


if __name__ == "__main__":
    main()
