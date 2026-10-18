"""Gold-blind projection for persisted offline DSRR decompositions.

The source decomposition records are enriched artifacts and may contain answer
and evidence fields for offline inspection. Runtime consumers must receive only
the schema below; this module rejects rather than preserves extra fields.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from hipporag.offline_decomposition import FIELD, validate_decomposition

RUNTIME_FIELDS = frozenset({"id", "question", FIELD})
GOLD_DENYLIST = frozenset({
    "answer", "answers", "reference", "gold_docs", "gold_evidence",
    "official_evidence", "supporting_facts", "gold_chunk_ids", "is_supporting",
})


def project_decomposition_record(path: Path | str, *, expected_id: str, expected_question: str) -> dict:
    """Load and project one persisted decomposition record without retaining Gold.

    Parse is intentionally followed immediately by a whitelist projection.  The
    returned object cannot contain a source answer/evidence field and callers
    never receive the original record.
    """
    raw = json.loads(Path(path).read_text(encoding="utf8"))
    if raw.get("id") != expected_id or raw.get("question") != expected_question:
        raise ValueError("Offline decomposition identity mismatch")
    value = raw.get(FIELD)
    if not validate_decomposition(value, expected_question):
        raise ValueError("Missing/invalid offline decomposition: " + expected_id)
    projected = {"id": expected_id, "question": expected_question, FIELD: list(value)}
    if set(projected) != RUNTIME_FIELDS or set(projected) & GOLD_DENYLIST:
        raise AssertionError("Runtime decomposition projection leaked forbidden fields")
    return projected


def runtime_projection_fingerprint(records: list[dict]) -> str:
    """Fingerprint precisely the Gold-blind payload used by a runner."""
    for row in records:
        if set(row) != RUNTIME_FIELDS or set(row) & GOLD_DENYLIST:
            raise ValueError("Invalid runtime projection record")
    payload = json.dumps(records, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf8")).hexdigest()
