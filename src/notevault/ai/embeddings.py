"""Local text embeddings for notes (sentence-transformers with deterministic fallback)."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

import numpy as np

_SYNONYM_GROUPS: list[tuple[str, ...]] = [
    ("thesis", "dissertation", "viva", "defense", "research", "paper", "academic"),
    ("prep", "checklist", "prepare", "plan", "todo", "tasks", "agenda"),
    ("grocery", "supermarket", "milk", "bread", "food", "shopping", "produce"),
    ("workout", "gym", "exercise", "fitness", "cardio", "weights", "run"),
    ("budget", "finance", "expenses", "money", "salary", "invoice", "tax"),
    ("python", "fastapi", "code", "api", "backend", "sql", "database", "docker"),
    ("meeting", "standup", "sync", "call", "notes", "minutes", "team"),
    ("travel", "flight", "hotel", "itinerary", "trip", "vacation", "booking"),
]

_CONCEPT_MAP: dict[str, int] = {}
for _cid, _group in enumerate(_SYNONYM_GROUPS):
    for _word in _group:
        _CONCEPT_MAP[_word] = _cid

_DIM = 128
_st_model: Any = None


def _get_st_model() -> Any:
    global _st_model
    if _st_model is None:
        from sentence_transformers import SentenceTransformer

        _st_model = SentenceTransformer("all-MiniLM-L6-v2")
    return _st_model


def compute_embedding(text: str, use_transformer: bool = False) -> list[float]:
    """Compute an L2-normalized embedding vector for *text*."""
    if use_transformer:
        try:
            model = _get_st_model()
            vec = model.encode(text, normalize_embeddings=True)
            return [float(x) for x in vec]
        except Exception:
            pass

    vec = np.zeros(_DIM, dtype=np.float32)
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    for tok in tokens:
        # Concept cluster bucket (first 32 dims)
        if tok in _CONCEPT_MAP:
            vec[_CONCEPT_MAP[tok]] += 2.5
        # Deterministic hashed token + char-trigram buckets (remaining dims)
        h = int(hashlib.blake2b(tok.encode("utf-8"), digest_size=4).hexdigest(), 16)
        idx = 32 + (h % (_DIM - 32))
        vec[idx] += 1.0

    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec = vec / norm
    return [float(x) for x in vec]


def serialize_embedding(vec: list[float]) -> str:
    return json.dumps(vec)


def deserialize_embedding(raw: str | None) -> np.ndarray | None:
    if not raw:
        return None
    return np.array(json.loads(raw), dtype=np.float32)


def cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))
