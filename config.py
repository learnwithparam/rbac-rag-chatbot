"""
Config
======

Single source of truth for env-driven configuration. Everything the app
reads from the environment lives here so the rest of the codebase never
touches `os.environ` directly.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ----------------------------------------------------------------------------
# Storage paths
# ----------------------------------------------------------------------------
DATA_DIR = Path(os.getenv("DATA_DIR", "./data"))
USER_DB_PATH = DATA_DIR / "users.json"
SESSION_DB_PATH = DATA_DIR / "sessions.json"
DOCUMENTS_DIR = DATA_DIR / "documents"
CHROMA_PERSIST_DIR = Path(os.getenv("CHROMA_PERSIST_DIR", "./chroma_db"))

DATA_DIR.mkdir(parents=True, exist_ok=True)
DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)
CHROMA_PERSIST_DIR.mkdir(parents=True, exist_ok=True)

# ----------------------------------------------------------------------------
# Roles
# ----------------------------------------------------------------------------
ROLES = ["finance", "engineering", "admin"]

# ----------------------------------------------------------------------------
# Auth
# ----------------------------------------------------------------------------
SESSION_EXPIRY_SECONDS = int(os.getenv("SESSION_EXPIRY_SECONDS", "3600"))
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 10
PBKDF2_ITERATIONS = 100_000

# ----------------------------------------------------------------------------
# Rate limiting
# ----------------------------------------------------------------------------
RATE_LIMIT_MAX_REQUESTS = int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "10"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))

# ----------------------------------------------------------------------------
# Embeddings
# ----------------------------------------------------------------------------
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")

# ----------------------------------------------------------------------------
# Server
# ----------------------------------------------------------------------------
GRADIO_SERVER_NAME = os.getenv("GRADIO_SERVER_NAME", "0.0.0.0")
GRADIO_SERVER_PORT = int(os.getenv("GRADIO_SERVER_PORT", "7860"))
