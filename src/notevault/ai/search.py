"""Semantic and hybrid search over user notes."""
from __future__ import annotations

import re

from notevault.ai.embeddings import compute_embedding, cosine_sim, deserialize_embedding
from notevault.models.note import Note


def _keyword_score(query: str, title: str, content: str) -> float:
    q_tokens = set(re.findall(r"[a-z0-9]+", query.lower()))
    if not q_tokens:
        return 0.0
    doc_tokens = set(re.findall(r"[a-z0-9]+", f"{title} {content}".lower()))
    overlap = len(q_tokens & doc_tokens)
    return overlap / len(q_tokens)


def rank_notes_semantic(
    query: str,
    notes: list[Note],
    hybrid: bool = False,
    limit: int = 20,
) -> list[tuple[Note, float]]:
    """Rank *notes* by cosine similarity (or hybrid keyword+semantic score)."""
    if not notes:
        return []

    q_vec = compute_embedding(query)
    import numpy as np

    q_arr = np.array(q_vec, dtype=np.float32)
    scored: list[tuple[Note, float]] = []
    for note in notes:
        n_arr = deserialize_embedding(note.embedding_json)
        if n_arr is None:
            n_arr = np.array(compute_embedding(f"{note.title} {note.content}"), dtype=np.float32)
        sem = cosine_sim(q_arr, n_arr)
        if hybrid:
            kw = _keyword_score(query, note.title, note.content)
            score = 0.65 * sem + 0.35 * kw
        else:
            score = sem
        scored.append((note, round(float(score), 4)))

    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored[:limit]
