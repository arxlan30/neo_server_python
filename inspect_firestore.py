#!/usr/bin/env python3
"""Print your Firestore structure so we can match the Neo server to your data.

Run from the server folder (after run.ps1 has set up venv once):

    .\venv\Scripts\python inspect_firestore.py

Paste the output into chat (pins are redacted automatically).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow running from server/ without installing as package
sys.path.insert(0, str(Path(__file__).resolve().parent))

from neo_server.config import get_settings
from neo_server.firebase_client import db, init_firebase

REDACT = {"pin", "password", "recovery_pass", "token"}


def redact(data: dict) -> dict:
    out = {}
    for key, value in data.items():
        if key.lower() in REDACT:
            out[key] = "***REDACTED***"
        elif isinstance(value, dict):
            out[key] = redact(value)
        else:
            out[key] = value
    return out


def main() -> None:
    settings = get_settings()
    init_firebase(settings)

    print("=" * 60)
    print("NEO FIRESTORE INSPECTOR")
    print("=" * 60)
    print(f"Project:  {settings.firebase_project_id}")
    print(f"Server .env expects:")
    print(f"  USERS_COLLECTION={settings.users_collection}")
    print(f"  CONVERSATIONS_COLLECTION={settings.conversations_collection}")
    print(f"  MESSAGES_SUBCOLLECTION={settings.messages_subcollection}")
    print(f"  USER_NEO_ID_FIELD={settings.user_neo_id_field}")
    print(f"  USER_PIN_FIELD={settings.user_pin_field}")
    print()

    collections = list(db().collections())
    if not collections:
        print("No root collections found (or no read permission).")
        return

    print(f"Root collections ({len(collections)}):")
    for col in collections:
        print(f"  - {col.id}")

    print()
    print("-" * 60)
    print("Sample documents (1 per collection, sensitive fields redacted):")
    print("-" * 60)

    for col in collections:
        print(f"\n## Collection: {col.id}")
        docs = list(col.limit(2).stream())
        if not docs:
            print("  (empty)")
            continue

        for i, doc in enumerate(docs):
            data = doc.to_dict() or {}
            print(f"\n  Document {i + 1} id={doc.id}")
            print(json.dumps(redact(data), indent=4, default=str))

            subcols = list(doc.reference.collections())
            if subcols:
                print(f"  Subcollections under {doc.id}:")
                for sub in subcols:
                    sub_docs = list(sub.limit(1).stream())
                    print(f"    - {sub.id} ({len(sub_docs)} sample)")
                    if sub_docs:
                        sample = sub_docs[0].to_dict() or {}
                        print(
                            json.dumps(
                                redact(sample),
                                indent=6,
                                default=str,
                            )
                        )

    print()
    print("=" * 60)
    print("Copy everything above and paste it in chat.")
    print("=" * 60)


if __name__ == "__main__":
    main()
