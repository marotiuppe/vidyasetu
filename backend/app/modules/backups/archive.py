"""The backup file: gzipped JSON lines, encrypted in chunks with AES-256-GCM.

Layout: magic, 16-byte salt, then chunks of (4-byte length, ciphertext). The key is derived from
BACKUP_ENCRYPTION_KEY and the salt. The last chunk is marked, so a cut-off file is rejected.
Plain data is never written to disk.
"""

import base64
import io
import os
from collections.abc import Iterator
from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from typing import IO, Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import Column, Date, DateTime, LargeBinary, Numeric, Time
from sqlalchemy import Enum as SqlEnum

MAGIC = b"VSBK1\n"
CHUNK = 1024 * 1024
FORMAT = 1
_MORE, _LAST = b"0", b"1"


def _cipher(passphrase: str, salt: bytes) -> AESGCM:
    kdf = HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=b"vidyasetu-backup")
    return AESGCM(kdf.derive(passphrase.encode()))


class EncryptingWriter(io.RawIOBase):
    """A write-only file that encrypts into `out`. Close it to finish the file."""

    def __init__(self, out: IO[bytes], passphrase: str) -> None:
        super().__init__()
        salt = os.urandom(16)
        self._out = out
        self._aes = _cipher(passphrase, salt)
        self._buffer = bytearray()
        self._index = 0
        out.write(MAGIC + salt)

    def writable(self) -> bool:
        return True

    def write(self, data: Any) -> int:
        self._buffer += data
        while len(self._buffer) > CHUNK:
            self._emit(bytes(self._buffer[:CHUNK]), _MORE)
            del self._buffer[:CHUNK]
        return len(data)

    def close(self) -> None:
        if not self.closed:
            self._emit(bytes(self._buffer), _LAST)
            self._buffer.clear()
        super().close()

    def _emit(self, plain: bytes, mark: bytes) -> None:
        # The key is new for every file, so a counter is a safe nonce.
        sealed = self._aes.encrypt(self._index.to_bytes(12, "big"), plain, mark)
        self._index += 1
        self._out.write(len(sealed).to_bytes(4, "big") + sealed)


def decrypt_chunks(source: IO[bytes], passphrase: str) -> Iterator[bytes]:
    if source.read(len(MAGIC)) != MAGIC:
        raise ValueError("Not a Vidyasetu backup file")
    aes = _cipher(passphrase, source.read(16))
    index = 0
    header = source.read(4)
    while header:
        sealed = source.read(int.from_bytes(header, "big"))
        header = source.read(4)
        try:
            yield aes.decrypt(index.to_bytes(12, "big"), sealed, _MORE if header else _LAST)
        except InvalidTag:
            raise ValueError("Wrong key, or the file is damaged or incomplete") from None
        index += 1
    if index == 0:
        raise ValueError("The file is empty or incomplete")


def encode(column: Column[Any], value: Any) -> Any:
    if value is None:
        return None
    if isinstance(column.type, SqlEnum) and isinstance(value, Enum):
        return value.name if value.name in column.type.enums else value.value
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    if isinstance(value, Decimal):
        return str(value)
    return value


def decode(column: Column[Any], value: Any) -> Any:
    if value is None:
        return None
    kind = column.type
    if isinstance(kind, DateTime):
        return datetime.fromisoformat(value)
    if isinstance(kind, Date):
        return date.fromisoformat(value)
    if isinstance(kind, Time):
        return time.fromisoformat(value)
    if isinstance(kind, LargeBinary):
        return base64.b64decode(value)
    if isinstance(kind, Numeric):
        return Decimal(value)
    return value
