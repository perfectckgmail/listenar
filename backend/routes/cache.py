"""Cache inspection and cleanup endpoints."""

import asyncio

from fastapi import APIRouter

from .. import models
from ..services import cache_cleanup

router = APIRouter(prefix="/cache", tags=["cache"])

BYTES_PER_MB = 1024 * 1024


def _to_item(entry: cache_cleanup.CacheEntry) -> models.CacheItem:
    """Turn a scanned entry into the shape the API answers with."""
    return models.CacheItem(
        category=entry.category,
        name=entry.name,
        path=str(entry.paths[0]) if entry.paths else "",
        size_mb=round(entry.size_bytes / BYTES_PER_MB, 1),
    )


@router.get("/usage", response_model=models.CacheUsageResponse)
async def get_cache_usage():
    """Report the files on the disk that nothing needs any more."""
    entries = await asyncio.to_thread(cache_cleanup.scan_cache)
    items = [_to_item(entry) for entry in entries]
    return models.CacheUsageResponse(
        items=items,
        total_mb=round(sum(entry.size_bytes for entry in entries) / BYTES_PER_MB, 1),
    )


@router.post("/clean", response_model=models.CacheCleanupResponse)
async def clean_cache():
    """Delete the files on the disk that nothing needs any more."""
    removed, freed = await asyncio.to_thread(cache_cleanup.clean_cache)
    return models.CacheCleanupResponse(
        items=[_to_item(entry) for entry in removed],
        freed_mb=round(freed / BYTES_PER_MB, 1),
        removed=len(removed),
    )
