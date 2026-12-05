"""Random tokens. Only SHA-256 hashes of tokens are stored in the database."""

import hashlib
import hmac
import secrets


def new_token() -> str:
    """256-bit random token, URL-safe."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def tokens_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
