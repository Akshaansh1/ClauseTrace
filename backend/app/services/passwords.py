"""Hash and check passwords. The password itself is never stored.

Argon2id is slow and uses a lot of memory on purpose, so that someone who steals the database can
only try a few guesses per second. `hash` also adds a new random salt every time: two people with
the same password get different hashes, and a precomputed list of hashes is useless. The salt is
kept inside the hash text, because checking a password needs it and it does not have to be secret.
"""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MIN_LENGTH = 10
MAX_LENGTH = 128  # hashing a huge password would waste time and memory

# Settings recommended by OWASP: 19 MiB of memory, 2 rounds, 1 thread.
_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)

# Checked when an email has no account, so that the answer takes just as long as for a real one.
_NOBODY = _hasher.hash("no account has this password")


def hash_password(password: str) -> str:
    return _hasher.hash(_to_bytes(password))


def password_matches(password_hash: str | None, password: str) -> bool:
    try:
        _hasher.verify(password_hash or _NOBODY, _to_bytes(password))
    except VerificationError, InvalidHashError:
        return False
    return password_hash is not None


def _to_bytes(password: str) -> bytes:
    # "surrogatepass" accepts every character, even broken ones that UTF-8 normally refuses.
    return password.encode("utf-8", "surrogatepass")
