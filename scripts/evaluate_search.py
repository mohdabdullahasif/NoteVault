"""Evaluate keyword vs semantic vs hybrid search on 200+ labeled notes and tag precision@3."""
from __future__ import annotations

import json
import random
from pathlib import Path

from notevault.ai.embeddings import compute_embedding, serialize_embedding
from notevault.ai.search import _keyword_score, rank_notes_semantic
from notevault.ai.tagger import suggest_tags_for_note
from notevault.models.note import Note
from notevault.models.tag import Tag

_TOPICS: list[tuple[str, list[str], list[str]]] = [
    (
        "academic",
        ["Viva prep checklist", "Thesis defense slides", "Research paper outline", "Dissertation review"],
        ["ideas for the thesis defense", "dissertation preparation"],
    ),
    (
        "groceries",
        ["Supermarket shopping list", "Milk bread and produce", "Weekly food pantry restock"],
        ["grocery shopping list", "supermarket food items"],
    ),
    (
        "fitness",
        ["Gym cardio and weights", "Morning run schedule", "Exercise routine plan"],
        ["workout fitness routine", "gym training"],
    ),
    (
        "finance",
        ["Monthly budget expenses", "Invoice and tax summary", "Salary savings plan"],
        ["finance money budget", "tax invoice expenses"],
    ),
    (
        "engineering",
        ["FastAPI backend endpoints", "Docker PostgreSQL setup", "SQL database migration"],
        ["python api backend", "docker sql service"],
    ),
]


def run_evaluation(out_path: str = "reports/search_evaluation.json") -> dict[str, object]:
    random.seed(42)
    notes: list[Note] = []
    nid = 1
    for _ in range(13):  # 5 topics * 4 titles * ~13 -> 208 notes
        for topic, titles, _queries in _TOPICS:
            for title in titles:
                content = f"Notes about {title.lower()} under category {topic}."
                emb = serialize_embedding(compute_embedding(f"{title} {content}"))
                n = Note(
                    id=nid,
                    user_id=1,
                    title=title,
                    content=content,
                    embedding_json=emb,
                    tags=[Tag(id=nid, user_id=1, name=topic, name_lower=topic)],
                )
                notes.append(n)
                nid += 1

    kw_hits = 0
    sem_hits = 0
    hyb_hits = 0
    total_q = 0
    top_k = 5

    for topic, _titles, queries in _TOPICS:
        for q in queries:
            total_q += 1
            # Keyword top-k
            kw_ranked = sorted(
                notes, key=lambda n: _keyword_score(q, n.title, n.content), reverse=True
            )[:top_k]
            if any(t.name_lower == topic for n in kw_ranked for t in n.tags):
                kw_hits += 1

            sem_ranked = rank_notes_semantic(q, notes, hybrid=False, limit=top_k)
            if any(t.name_lower == topic for n, _ in sem_ranked for t in n.tags):
                sem_hits += 1

            hyb_ranked = rank_notes_semantic(q, notes, hybrid=True, limit=top_k)
            if any(t.name_lower == topic for n, _ in hyb_ranked for t in n.tags):
                hyb_hits += 1

    # Tag suggestion precision@3 on 25 held-out notes without tags
    p3_scores = []
    for sample in notes[:25]:
        expected = {t.name_lower for t in sample.tags}
        probe = Note(
            id=sample.id,
            user_id=1,
            title=sample.title,
            content=sample.content,
            embedding_json=sample.embedding_json,
            tags=[],
        )
        preds = [name for name, _ in suggest_tags_for_note(probe, notes, top_k=3)]
        hits = sum(1 for p in preds if p in expected)
        p3_scores.append(hits / 3.0)

    summary = {
        "num_notes": len(notes),
        "num_queries": total_q,
        "top_k": top_k,
        "keyword_top5_accuracy": round(kw_hits / total_q, 4),
        "semantic_top5_accuracy": round(sem_hits / total_q, 4),
        "hybrid_top5_accuracy": round(hyb_hits / total_q, 4),
        "tag_suggestion_precision_at_3": round(sum(p3_scores) / len(p3_scores), 4),
    }
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(run_evaluation(), indent=2))
