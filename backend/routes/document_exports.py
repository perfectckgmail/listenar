"""Background export endpoints for documents.

``POST /documents/exports`` starts an export and returns the job right
away; the document is spoken in the background.  The client polls
``GET /documents/exports/{job_id}`` for the progress and downloads the
finished file from ``GET /documents/exports/{job_id}/audio``.
"""

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..services import document_exports, documents, profiles
from ..utils.http import safe_content_disposition

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/documents/exports", response_model=models.DocumentExportJob)
async def start_document_export(
    data: models.DocumentExportRequest,
    db: Session = Depends(get_db),
):
    """Start speaking a document in the background.

    The job is returned immediately.  Its audio is written to an MP3 file
    that can be downloaded once the job is done.
    """
    session = documents.open_session(db, data.doc_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Document is not open. Call /documents/extract first.")
    if not session.chunks:
        raise HTTPException(status_code=400, detail="This document has nothing to read.")

    try:
        profile = profiles.resolve_profile(db, data.profile_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    engine = data.engine or profiles.default_engine_for_profile(profile)
    try:
        profiles.validate_profile_engine(profile, engine)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    job = document_exports.start_export(
        session=session,
        profile_id=profile.id,
        engine=engine,
        model_size=data.model_size,
        language=data.language,
        seed=data.seed,
        instruct=data.instruct,
        pitch=data.pitch,
        normalize=data.normalize,
        translate=data.translate,
        translation_model=data.translation_model,
        translation_source=data.translation_source,
        translation_target=data.translation_target,
    )
    return document_exports.to_model(job)


@router.get("/documents/exports", response_model=models.DocumentExportListResponse)
async def list_document_exports():
    """List the export jobs, newest first."""
    return models.DocumentExportListResponse(
        jobs=[document_exports.to_model(job) for job in document_exports.list_jobs()]
    )


@router.get("/documents/exports/{job_id}", response_model=models.DocumentExportJob)
async def read_document_export(job_id: str):
    """Read one export job and its progress."""
    job = document_exports.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Export not found")
    return document_exports.to_model(job)


@router.post("/documents/exports/{job_id}/cancel", response_model=models.DocumentExportJob)
async def cancel_document_export(job_id: str):
    """Stop a running export.

    The job stays in the list so the reader can see that it was cancelled;
    deleting it is a separate step.
    """
    if not document_exports.cancel_job(job_id):
        raise HTTPException(status_code=404, detail="Export not found")
    job = document_exports.get_job(job_id)
    return document_exports.to_model(job)


@router.delete("/documents/exports/{job_id}")
async def delete_document_export(job_id: str):
    """Remove an export job and its audio file."""
    if not document_exports.delete_job(job_id):
        raise HTTPException(status_code=404, detail="Export not found")
    return {"deleted": True, "job_id": job_id}


@router.get("/documents/exports/{job_id}/audio")
async def download_document_export(job_id: str):
    """Download the MP3 file of a finished export."""
    job = document_exports.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Export not found")
    if job.status != "done" or not job.audio_path:
        raise HTTPException(status_code=409, detail="The export is not finished yet.")

    path = Path(job.audio_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="The exported file is missing.")

    filename = job.audio_name or f"{job.title}.mp3"
    return FileResponse(
        path,
        media_type="audio/mpeg",
        headers={"Content-Disposition": safe_content_disposition("attachment", filename)},
    )
