"""信息本体网 · 社会世界模型词表 API。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response

from ..services import vocabulary

router = APIRouter(prefix="/api/info-ontology", tags=["info-ontology"])


def _no_store(response: Response) -> None:
    """重新导入词表后立即生效，避免浏览器缓存旧树。"""

    response.headers["Cache-Control"] = "no-store"


@router.get("", summary="完整词表树与统计")
def vocabulary_document(response: Response) -> dict:
    _no_store(response)
    try:
        return vocabulary.load()
    except vocabulary.VocabularyNotReady as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/summary", summary="词表统计摘要")
def vocabulary_summary(response: Response) -> dict:
    _no_store(response)
    try:
        return vocabulary.summary()
    except vocabulary.VocabularyNotReady as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
