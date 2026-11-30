"""Translation endpoints.

Three things live here:

* ``GET /translation/models`` -- the models that can translate, with their
  download state, and the language pairs they cover.
* ``POST /translation/text`` -- translate a piece of text.
* ``POST /translation/document`` -- translate a whole document and attach the
  translation to the open session, so the reader speaks the translation from
  the next chunk on and a captured excerpt can quote both languages.

Nothing is downloaded behind the user's back: a model that is not on disk
fails with a clear message, and the client asks before it fetches one.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..services import documents, translation

router = APIRouter()
logger = logging.getLogger(__name__)


def _is_downloaded(config) -> bool:
    """Whether the weights of a model are already on disk."""
    from ..backends.base import ANY_WEIGHT_EXTENSIONS, is_model_cached

    return is_model_cached(config.hf_repo_id, weight_extensions=ANY_WEIGHT_EXTENSIONS)


def _model_info(config, *, downloading: bool) -> models.TranslationModelInfo:
    """Build the API representation of one translation model."""
    return models.TranslationModelInfo(
        model_name=config.model_name,
        display_name=config.display_name,
        engine=config.engine,
        family="marian" if config.engine == "marian" else "qwen3",
        hf_repo_id=config.hf_repo_id,
        model_size=config.model_size,
        source_language=config.translation_source,
        target_language=config.translation_target,
        size_mb=config.size_mb,
        downloaded=_is_downloaded(config),
        loading=downloading,
        shared_with=config.shared_with,
    )


@router.get("/translation/models", response_model=models.TranslationModelListResponse)
async def list_translation_models(
    source_language: str | None = Query(None),
    target_language: str | None = Query(None),
):
    """List the models that can translate, and the language pairs they cover.

    The list can be narrowed to one language pair, which is what the reader
    does: it shows the models that can do the job the reader picked.
    """
    from ..backends import get_translation_model_configs
    from ..utils.tasks import get_task_manager

    active = {task.model_name for task in get_task_manager().get_pending_downloads()}

    configs = get_translation_model_configs()
    if source_language or target_language:
        configs = [config for config in configs if _matches_pair(config, source_language, target_language)]

    infos = [_model_info(config, downloading=config.model_name in active) for config in configs]

    pairs = [
        models.TranslationPairInfo(
            source_language=config.translation_source or "",
            target_language=config.translation_target or "",
            model_name=config.model_name,
            downloaded=_is_downloaded(config),
        )
        for config in get_translation_model_configs()
        if config.engine == "marian"
    ]

    return models.TranslationModelListResponse(models=infos, pairs=pairs)


def _matches_pair(config, source_language: str | None, target_language: str | None) -> bool:
    """Whether a model can translate the given pair.

    A model with a fixed pair only ever does that pair.  A multilingual model
    does any pair between the languages the app knows about.
    """
    if config.engine != "marian":
        return True
    if source_language and config.translation_source != source_language:
        return False
    if target_language:
        return config.translation_target == target_language
    return True


@router.post("/translation/text", response_model=models.TranslationResponse)
async def translate_text(data: models.TranslationRequest):
    """Translate a piece of text."""
    try:
        translated = await translation.translate_text(
            data.text,
            model_name=data.model_name,
            source_language=data.source_language,
            target_language=data.target_language,
        )
    except translation.TranslationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except FileNotFoundError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return models.TranslationResponse(
        translation=translated,
        model_name=data.model_name,
        source_language=data.source_language,
        target_language=data.target_language,
    )


@router.post("/translation/document", response_model=models.DocumentSession)
async def translate_document(
    data: models.DocumentTranslateRequest,
    db: Session = Depends(get_db),
):
    """Translate a whole document and attach it to the open session.

    The reader speaks the translation from the next chunk on, and the
    captured excerpts quote both languages.
    """
    session = documents.open_session(db, data.doc_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Document is not open. Call /documents/extract first.")

    try:
        spec = translation.resolve_model(data.model_name)
        sources = [sentence.display_text for sentence in session.sentences]
        translations = await translation.translate_sentences(
            sources,
            model_name=data.model_name,
            source_language=data.source_language,
            target_language=data.target_language,
        )
    except translation.TranslationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except FileNotFoundError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    documents.apply_translation(
        session,
        translations,
        source_language=data.source_language,
        target_language=data.target_language,
        model_name=data.model_name,
        model_display_name=spec.display_name,
    )
    logger.info(
        "Translated %s into %s with %s (%d sentences)",
        session.title,
        data.target_language,
        spec.display_name,
        len(translations),
    )
    return session


@router.post("/translation/document/clear", response_model=models.DocumentSession)
async def clear_document_translation(
    doc_id: str = Query(...),
    db: Session = Depends(get_db),
):
    """Take the translation off a document, back to the original wording."""
    session = documents.open_session(db, doc_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Document is not open. Call /documents/extract first.")
    documents.clear_translation(session)
    return session
