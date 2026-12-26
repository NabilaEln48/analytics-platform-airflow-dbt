"""Shared FastAPI dependencies (connection + settings from app state)."""
from __future__ import annotations

import sqlite3

from fastapi import Request

from app.config import Settings


def get_conn(request: Request) -> sqlite3.Connection:
    return request.app.state.conn


def get_settings(request: Request) -> Settings:
    return request.app.state.settings
