"""AI search and tagging exports."""
from notevault.ai.embeddings import compute_embedding, serialize_embedding
from notevault.ai.search import rank_notes_semantic
from notevault.ai.tagger import suggest_tags_for_note

__all__ = [
    "compute_embedding",
    "rank_notes_semantic",
    "serialize_embedding",
    "suggest_tags_for_note",
]
