from __future__ import annotations

import sqlite3
from pathlib import Path


def require_file(path_value: str, label: str) -> Path:
    path = Path(path_value)
    if not path.exists():
        raise FileNotFoundError(f"{label} not found: {path}")
    return path


def ensure_parent_dir(path_value: str) -> Path:
    path = Path(path_value)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def connect_existing_db(db_path: str) -> sqlite3.Connection:
    require_file(db_path, "Database file")
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def init_sqlite_db(db_path: str, schema_path: str) -> sqlite3.Connection:
    ensure_parent_dir(db_path)
    connection = sqlite3.connect(db_path)
    with open(schema_path, "r", encoding="utf-8") as schema_file:
        connection.executescript(schema_file.read())
    connection.commit()
    connection.row_factory = sqlite3.Row
    return connection


def read_text_file(path_value: str, label: str) -> str:
    path = require_file(path_value, label)
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"{label} is empty: {path}")
    return text
