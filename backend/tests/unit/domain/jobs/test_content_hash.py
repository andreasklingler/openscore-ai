import pytest

from app.domain.jobs.content_hash import (
    ContentHash,
    content_hash_of_bytes,
)

# SHA-256 of the three bytes b"abc", from the FIPS 180-2 test vectors.
SHA256_OF_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_content_hash_of_bytes_is_the_sha256_hex_digest() -> None:
    content_hash = content_hash_of_bytes(b"abc")

    assert content_hash == ContentHash(sha256_hex=SHA256_OF_ABC)


def test_content_hash_of_equal_bytes_is_equal() -> None:
    first_hash = content_hash_of_bytes(b"same page")
    second_hash = content_hash_of_bytes(b"same page")

    assert first_hash == second_hash


def test_content_hash_of_different_bytes_differs() -> None:
    first_hash = content_hash_of_bytes(b"page one")
    second_hash = content_hash_of_bytes(b"page two")

    assert first_hash != second_hash


@pytest.mark.parametrize(
    "invalid_hex",
    [
        "",
        SHA256_OF_ABC[:-1],
        SHA256_OF_ABC + "0",
        SHA256_OF_ABC.upper(),
        "../" + SHA256_OF_ABC[3:],
        SHA256_OF_ABC[:-1] + "g",
    ],
    ids=["empty", "too short", "too long", "uppercase", "path traversal", "not hexadecimal"],
)
def test_content_hash_rejects_anything_but_64_lowercase_hex_characters(invalid_hex: str) -> None:
    with pytest.raises(ValueError, match="64 lowercase hexadecimal"):
        ContentHash(sha256_hex=invalid_hex)
