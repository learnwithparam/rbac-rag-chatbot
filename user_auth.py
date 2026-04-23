"""
User auth
=========

File-backed user store with PBKDF2-HMAC-SHA256 password hashing, per-user
salts, session tokens, and account lockout.

This is pedagogical, not production. For a real system replace the JSON
file with Postgres (see Challenge 5 in the README) and swap opaque tokens
for JWTs (Challenge 4).
"""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional, Tuple

from config import (
    LOCKOUT_MINUTES,
    MAX_FAILED_ATTEMPTS,
    PBKDF2_ITERATIONS,
    ROLES,
    SESSION_DB_PATH,
    SESSION_EXPIRY_SECONDS,
    USER_DB_PATH,
)

logger = logging.getLogger(__name__)


class UserAuth:
    def __init__(
        self,
        user_db_path: Path = USER_DB_PATH,
        session_db_path: Path = SESSION_DB_PATH,
    ) -> None:
        self.user_db_path = user_db_path
        self.session_db_path = session_db_path
        self.users: Dict[str, dict] = self._load_users()
        self.sessions: Dict[str, dict] = self._load_sessions()
        self._cleanup_expired_sessions()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _load_users(self) -> Dict[str, dict]:
        if self.user_db_path.exists():
            with open(self.user_db_path, "r") as f:
                return json.load(f)

        default_users: Dict[str, dict] = {}
        for username, password, role in [
            ("admin", "admin123", "admin"),
            ("finance_user", "finance123", "finance"),
            ("engineering_user", "engineering123", "engineering"),
        ]:
            salt = self._generate_salt()
            default_users[username] = {
                "password_hash": self._hash_password(password, salt),
                "role": role,
                "salt": salt,
                "failed_attempts": 0,
                "last_attempt": None,
            }
        self._save_users(default_users)
        logger.info("Seeded default users: admin, finance_user, engineering_user")
        return default_users

    def _load_sessions(self) -> Dict[str, dict]:
        if self.session_db_path.exists():
            with open(self.session_db_path, "r") as f:
                return json.load(f)
        return {}

    def _save_users(self, users: Optional[Dict[str, dict]] = None) -> None:
        if users is None:
            users = self.users
        with open(self.user_db_path, "w") as f:
            json.dump(users, f, indent=2)

    def _save_sessions(self, sessions: Optional[Dict[str, dict]] = None) -> None:
        if sessions is None:
            sessions = self.sessions
        with open(self.session_db_path, "w") as f:
            json.dump(sessions, f, indent=2)

    # ------------------------------------------------------------------
    # Password hashing
    # ------------------------------------------------------------------
    def _generate_salt(self) -> str:
        return secrets.token_hex(16)

    def _hash_password(self, password: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt.encode(),
            PBKDF2_ITERATIONS,
        ).hex()

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    def _cleanup_expired_sessions(self) -> None:
        now = time.time()
        active = {t: s for t, s in self.sessions.items() if s.get("expiry", 0) > now}
        if len(active) != len(self.sessions):
            logger.info("Cleaned up %d expired sessions", len(self.sessions) - len(active))
            self.sessions = active
            self._save_sessions()

    def _generate_session_token(self) -> str:
        return secrets.token_urlsafe(32)

    def _check_account_lockout(self, username: str) -> bool:
        if username not in self.users:
            return False

        user = self.users[username]
        if user.get("failed_attempts", 0) < MAX_FAILED_ATTEMPTS:
            return False

        last_attempt = user.get("last_attempt")
        if not last_attempt:
            return False

        lockout_end = datetime.fromisoformat(last_attempt) + timedelta(minutes=LOCKOUT_MINUTES)
        if datetime.now() < lockout_end:
            return True

        user["failed_attempts"] = 0
        self._save_users()
        return False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def authenticate(self, username: str, password: str) -> Optional[Tuple[str, str]]:
        if self._check_account_lockout(username):
            logger.warning("Account locked: %s", username)
            return None

        if username not in self.users:
            logger.warning("Unknown user: %s", username)
            return None

        user = self.users[username]
        computed = self._hash_password(password, user["salt"])
        if user["password_hash"] != computed:
            user["failed_attempts"] = user.get("failed_attempts", 0) + 1
            user["last_attempt"] = datetime.now().isoformat()
            self._save_users()
            logger.warning("Bad password for %s (attempt %d)", username, user["failed_attempts"])
            return None

        user["failed_attempts"] = 0
        self._save_users()

        token = self._generate_session_token()
        self.sessions[token] = {
            "username": username,
            "role": user["role"],
            "expiry": time.time() + SESSION_EXPIRY_SECONDS,
        }
        self._save_sessions()
        logger.info("Authenticated %s as %s", username, user["role"])
        return token, user["role"]

    def validate_session(self, token: str) -> Optional[Tuple[str, str]]:
        if not token or token not in self.sessions:
            return None

        session = self.sessions[token]
        if session.get("expiry", 0) < time.time():
            del self.sessions[token]
            self._save_sessions()
            return None

        session["expiry"] = time.time() + SESSION_EXPIRY_SECONDS
        self._save_sessions()
        return session["username"], session["role"]

    def logout(self, token: str) -> bool:
        if token in self.sessions:
            del self.sessions[token]
            self._save_sessions()
            return True
        return False

    def add_user(self, username: str, password: str, role: str) -> bool:
        if username in self.users:
            logger.warning("User %s already exists", username)
            return False
        if role not in ROLES:
            logger.warning("Invalid role: %s", role)
            return False

        salt = self._generate_salt()
        self.users[username] = {
            "password_hash": self._hash_password(password, salt),
            "role": role,
            "salt": salt,
            "failed_attempts": 0,
            "last_attempt": None,
        }
        self._save_users()
        logger.info("Added user %s with role %s", username, role)
        return True

    def list_users(self) -> Dict[str, str]:
        return {username: data["role"] for username, data in self.users.items()}
