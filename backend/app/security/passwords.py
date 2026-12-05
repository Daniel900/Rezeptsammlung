"""Password hashing with Argon2id and a basic password policy."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Argon2id parameters (RFC 9106 "second recommended option", tuned for small servers):
# 64 MiB memory, 3 iterations, 4 lanes.
_hasher = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=4, hash_len=32, salt_len=16)

# A hash of a random password; used to spend the same time on unknown accounts (prevents user enumeration).
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing-equalisation")

MIN_LENGTH = 10
MAX_LENGTH = 256

# Small built-in deny list of very common passwords (English + German). Checked case-insensitively.
_COMMON = {
    "123456",
    "1234567",
    "12345678",
    "123456789",
    "1234567890",
    "12345678910",
    "0123456789",
    "password",
    "password1",
    "password12",
    "password123",
    "passwort",
    "passwort1",
    "passwort123",
    "qwertz",
    "qwertzuiop",
    "qwerty",
    "qwertyuiop",
    "qwerty123",
    "asdfghjkl",
    "yxcvbnm",
    "iloveyou",
    "ichliebedich",
    "hallo123",
    "hallo12345",
    "hallohallo",
    "letmein",
    "welcome",
    "willkommen",
    "willkommen1",
    "admin",
    "admin123",
    "administrator",
    "abc123",
    "abcdefghij",
    "1q2w3e4r",
    "1q2w3e4r5t",
    "1qaz2wsx",
    "zaq12wsx",
    "111111",
    "1111111111",
    "000000",
    "0000000000",
    "987654321",
    "9876543210",
    "sommer2024",
    "sommer2025",
    "sommer2026",
    "winter2024",
    "winter2025",
    "winter2026",
    "fussball",
    "fussball1",
    "schalke04",
    "borussia",
    "dragon",
    "monkey",
    "football",
    "baseball",
    "sunshine",
    "princess",
    "starwars",
    "superman",
    "trustno1",
    "michael",
    "master",
    "shadow",
    "killer",
    "computer",
    "internet",
    "geheim",
    "geheim123",
    "schatz",
    "schatzi",
    "lieblingsrezept",
    "rezepte",
    "rezeptsammlung",
    "kochbuch",
    "kochen123",
    "changeme",
    "changeme123",
    "passw0rd",
    "p@ssw0rd",
    "p@ssword",
}


class PasswordPolicyError(ValueError):
    pass


def check_policy(password: str, *, email: str | None = None) -> None:
    if len(password) < MIN_LENGTH:
        raise PasswordPolicyError("password_too_short")
    if len(password) > MAX_LENGTH:
        raise PasswordPolicyError("password_too_long")
    lowered = password.lower()
    if lowered in _COMMON or len(set(password)) < 4:
        raise PasswordPolicyError("password_too_common")
    if email and lowered == email.lower():
        raise PasswordPolicyError("password_equals_email")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def dummy_verify(password: str) -> None:
    verify_password(_DUMMY_HASH, password)
