"""Configuración cargada desde variables de entorno (.env)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    openwebui_base_url: str
    openwebui_api_key: str
    openwebui_kb_id: str
    openwebui_model: str
    app_port: int


def get_settings() -> Settings:
    """Lee la configuración activa refrescando .env si ha cambiado."""
    load_dotenv(ROOT_DIR / ".env", override=True)
    return Settings(
        openwebui_base_url=os.getenv("OPENWEBUI_BASE_URL", "http://127.0.0.1:3000").rstrip("/"),
        openwebui_api_key=os.getenv("OPENWEBUI_API_KEY", "").strip(),
        openwebui_kb_id=os.getenv("OPENWEBUI_KB_ID", "").strip(),
        openwebui_model=os.getenv("OPENWEBUI_MODEL", "").strip(),
        app_port=int(os.getenv("APP_PORT", "8001")),
    )
