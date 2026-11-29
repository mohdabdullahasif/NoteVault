"""Argon2id password hashing and strength validation."""
from __future__ import annotations

import re

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_ph = PasswordHasher()


def validate_password_strength(password: str) -> str | None:
    """Return an error reason if *password* is too weak, else None."""
    if len(password) < 8:
        return "Password must be at least 8 characters"
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain at least one letter and one digit"
    return None


def hash_password(password: str) -> str:
    """Hash *password* using Argon2id."""
    return _ph.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify *password* against *stored_hash* in constant time."""
    try:
        return _ph.verify(stored_hash, password)
    except VerifyMismatchError:
        return False
