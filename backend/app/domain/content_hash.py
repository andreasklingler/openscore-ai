"""Content hashes: the SHA-256 of a file's bytes, used as its name and as a cache key.

The same bytes always give the same hash, so a file uploaded or rendered twice is stored once,
and a page image's hash says whether the AI has already read that exact image.
"""

import hashlib
import re
from dataclasses import dataclass

SHA256_HEX_DIGEST_PATTERN = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True, kw_only=True)
class ContentHash:
    """The SHA-256 of some bytes, as 64 lowercase hexadecimal characters.

    The format is checked on creation, so a hash read from the database can never point a file
    path outside the file store.
    """

    sha256_hex: str

    def __post_init__(self) -> None:
        """Reject anything that is not 64 lowercase hexadecimal characters."""
        if SHA256_HEX_DIGEST_PATTERN.fullmatch(self.sha256_hex) is None:
            message = "A content hash must be 64 lowercase hexadecimal characters."
            raise ValueError(message)


def content_hash_of_bytes(content: bytes) -> ContentHash:
    """Return the SHA-256 content hash of the given bytes."""
    sha256_hex = hashlib.sha256(content).hexdigest()
    return ContentHash(sha256_hex=sha256_hex)
