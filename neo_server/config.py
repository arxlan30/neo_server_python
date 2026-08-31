from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

log = logging.getLogger("neo_server.config")


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    firebase_project_id: str
    firebase_storage_bucket: str
    credentials_path: Optional[Path]
    firebase_credentials_json: Optional[str]  # JSON string for cloud deployments
    users_collection: str
    conversations_collection: str
    messages_subcollection: str
    user_neo_id_field: str
    user_pin_field: str
    supabase_url: str
    supabase_service_key: str
    supabase_bucket: str
    storage_backend: str  # "supabase" or "firebase"


def get_settings() -> Settings:
    # Firebase credentials: prefer JSON env var (cloud), fall back to file path (local)
    firebase_json = os.getenv("FIREBASE_CREDENTIALS_JSON", "").strip()
    creds = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "./firebase-service-account.json")

    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    supabase_key = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    supabase_bucket = os.getenv("SUPABASE_BUCKET", "neo-media").strip()

    if supabase_url and supabase_key:
        storage_backend = "supabase"
    else:
        storage_backend = "firebase"
        if not supabase_url and not supabase_key:
            log.warning(
                "Supabase not configured — uploads use Firebase Storage. "
                "Set SUPABASE_URL and SUPABASE_SERVICE_KEY in server/.env"
            )

    return Settings(
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8080")),
        firebase_project_id=os.getenv("FIREBASE_PROJECT_ID", "neoone-d3486"),
        firebase_storage_bucket=os.getenv(
            "FIREBASE_STORAGE_BUCKET", "neoone-d3486.firebasestorage.app"
        ),
        credentials_path=Path(creds).resolve() if not firebase_json else None,
        firebase_credentials_json=firebase_json or None,
        users_collection=os.getenv("USERS_COLLECTION", "user"),
        conversations_collection=os.getenv("CONVERSATIONS_COLLECTION", "chat"),
        messages_subcollection=os.getenv("MESSAGES_SUBCOLLECTION", "messages"),
        user_neo_id_field=os.getenv("USER_NEO_ID_FIELD", "neo_id"),
        user_pin_field=os.getenv("USER_PIN_FIELD", "pin"),
        supabase_url=supabase_url,
        supabase_service_key=supabase_key,
        supabase_bucket=supabase_bucket,
        storage_backend=storage_backend,
    )
