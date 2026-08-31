from __future__ import annotations

import json
import logging
from typing import Any

import firebase_admin
from firebase_admin import credentials, firestore, storage
from google.api_core import exceptions as google_exceptions
from google.cloud.firestore_v1.base_query import FieldFilter

from neo_server.config import Settings, get_settings

log = logging.getLogger("neo_server.firebase")

_db: firestore.Client | None = None
_bucket = None
_initialized = False


def init_firebase(settings: Settings | None = None) -> None:
    global _db, _bucket, _initialized
    if _initialized:
        return

    settings = settings or get_settings()

    # Cloud deployment: credentials from JSON env var
    if settings.firebase_credentials_json:
        log.info("Using Firebase credentials from FIREBASE_CREDENTIALS_JSON env var")
        cred_dict = json.loads(settings.firebase_credentials_json)
        cred = credentials.Certificate(cred_dict)
    # Local development: credentials from file
    elif settings.credentials_path and settings.credentials_path.exists():
        log.info("Using Firebase credentials from file: %s", settings.credentials_path)
        cred = credentials.Certificate(str(settings.credentials_path))
    else:
        raise FileNotFoundError(
            f"Firebase credentials not found.\n"
            "Either set FIREBASE_CREDENTIALS_JSON env var with the JSON content "
            "of your service account key (recommended for cloud deployments),\n"
            "or place firebase-service-account.json in the project root."
        )

    firebase_admin.initialize_app(
        cred,
        {"storageBucket": settings.firebase_storage_bucket},
    )
    _db = firestore.client()
    _bucket = storage.bucket()
    _initialized = True
    log.info(
        "Firebase ready (project=%s, bucket=%s)",
        settings.firebase_project_id,
        settings.firebase_storage_bucket,
    )


def db() -> firestore.Client:
    if _db is None:
        init_firebase()
    assert _db is not None
    return _db


def bucket():
    if _bucket is None:
        init_firebase()
    return _bucket


def find_user_by_neo_id(settings: Settings, neo_id: str) -> tuple[str, dict[str, Any]] | None:
    query = (
        db()
        .collection(settings.users_collection)
        .where(filter=FieldFilter(settings.user_neo_id_field, "==", neo_id))
        .limit(1)
    )
    try:
        docs = list(query.stream(timeout=30))
    except (google_exceptions.GoogleAPICallError, google_exceptions.RetryError) as error:
        log.error("Firestore lookup failed for neo_id=%s: %s", neo_id, error)
        return None
    if not docs:
        return None
    doc = docs[0]
    return doc.id, doc.to_dict() or {}


def get_user_doc(user_id: str, settings: Settings) -> dict[str, Any] | None:
    doc = db().collection(settings.users_collection).document(user_id).get()
    if not doc.exists:
        return None
    data = doc.to_dict() or {}
    data.setdefault("docId", doc.id)
    return data
