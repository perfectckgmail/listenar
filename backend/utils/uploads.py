"""Read an upload without ever holding more than its ceiling in memory."""

import tempfile
from pathlib import Path

from fastapi import HTTPException, UploadFile

CHUNK_SIZE = 1024 * 1024


def _too_large(max_bytes: int) -> HTTPException:
    return HTTPException(
        status_code=413,
        detail=f"File too large (max {max_bytes // (1024 * 1024)} MB)",
    )


async def read_upload_bytes(file: UploadFile, *, max_bytes: int) -> bytes:
    """Read a whole upload into memory, refusing anything over *max_bytes*.

    The size is checked while the body streams in, so an oversized upload is
    rejected without ever being buffered in full.

    Args:
        file: The uploaded file.
        max_bytes: The largest upload accepted.

    Returns:
        The upload's bytes.

    Raises:
        HTTPException: 413 when the upload is over the ceiling.
    """
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(CHUNK_SIZE):
        total += len(chunk)
        if total > max_bytes:
            raise _too_large(max_bytes)
        chunks.append(chunk)
    return b"".join(chunks)


async def save_upload_to_temp(file: UploadFile, *, max_bytes: int, suffix: str = "") -> Path:
    """Stream an upload into a temporary file, refusing anything over *max_bytes*.

    Args:
        file: The uploaded file.
        max_bytes: The largest upload accepted.
        suffix: The extension the temporary file should carry.

    Returns:
        The path of the temporary file. The caller owns it and must remove it.

    Raises:
        HTTPException: 413 when the upload is over the ceiling.
    """
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        total = 0
        while chunk := await file.read(CHUNK_SIZE):
            total += len(chunk)
            if total > max_bytes:
                tmp_path = Path(tmp.name)
                break
            tmp.write(chunk)
        else:
            return Path(tmp.name)

    tmp_path.unlink(missing_ok=True)
    raise _too_large(max_bytes)
