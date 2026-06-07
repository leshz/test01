"""SHA-256 hashing and duplicate-detection services.

Per design §2.4 / §5.2: every upload is hashed BEFORE any S3 or OpenAI call,
and the hash is checked against `invoices.file_hash` (DB-level UNIQUE) to
short-circuit duplicates early — no storage or AI cost is incurred.
"""
import hashlib

from apps.invoices.models import Invoice


def compute_sha256(file_bytes: bytes) -> str:
    """Return the hex digest of the SHA-256 hash of the given bytes."""
    return hashlib.sha256(file_bytes).hexdigest()


def check_duplicate(file_hash: str) -> bool:
    """Return True if an Invoice with this file_hash already exists."""
    return Invoice.objects.filter(file_hash=file_hash).exists()
