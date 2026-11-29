"""Automatic tag suggestion using TF-IDF keywords and nearest-neighbor note tags."""
from __future__ import annotations

import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from notevault.ai.embeddings import compute_embedding, cosine_sim, deserialize_embedding
from notevault.models.note import Note


def suggest_tags_for_note(
    target: Note,
    user_notes: list[Note],
    top_k: int = 5,
) -> list[tuple[str, float]]:
    """Suggest up to *top_k* tags with confidence scores."""
    existing = {t.name_lower for t in target.tags}
    scores: dict[str, float] = {}

    # 1. Nearest-neighbor voting from user's tagged notes
    target_vec = deserialize_embedding(target.embedding_json)
    if target_vec is None:
        target_vec = np.array(compute_embedding(f"{target.title} {target.content}"), dtype=np.float32)

    for other in user_notes:
        if other.id == target.id or not other.tags:
            continue
        other_vec = deserialize_embedding(other.embedding_json)
        if other_vec is None:
            other_vec = np.array(
                compute_embedding(f"{other.title} {other.content}"), dtype=np.float32
            )
        sim = cosine_sim(target_vec, other_vec)
        if sim > 0.15:
            for tag in other.tags:
                if tag.name_lower not in existing:
                    scores[tag.name_lower] = max(scores.get(tag.name_lower, 0.0), sim)

    # 2. TF-IDF keyword extraction on target note
    corpus = [f"{n.title} {n.content}" for n in user_notes] or [f"{target.title} {target.content}"]
    target_text = f"{target.title} {target.content}".strip()
    if target_text:
        vec = TfidfVectorizer(stop_words="english", max_features=100)
        try:
            vec.fit(corpus)
            tfidf = vec.transform([target_text]).toarray()[0]
            names = vec.get_feature_names_out()
            top_idx = np.argsort(tfidf)[::-1][:top_k]
            for idx in top_idx:
                val = float(tfidf[idx])
                kw = str(names[idx])
                if val > 0.0 and kw not in existing and re.match(r"^[a-z]{3,}$", kw):
                    scores[kw] = max(scores.get(kw, 0.0), min(0.95, val))
        except ValueError:
            pass

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k]
    return [(name, round(conf, 4)) for name, conf in ranked]
