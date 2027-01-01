import logging
import re
import time

from fastapi import APIRouter, Depends, HTTPException, status
from qdrant_client import models

from backend.app.config import get_settings
from backend.app.database import get_database
from backend.app.document_scope import document_scope_filter
from backend.app.dependencies import current_user
from backend.app.schemas import ChatRequest
from backend.app.services import get_qdrant_client

logger = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])


@router.post("/chat")
def chat(payload: ChatRequest, user=Depends(current_user)):
    question = payload.question.strip()
    if not question:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Question cannot be blank")
    started = time.perf_counter()
    database = get_database()
    documents = list(
        database.documents.find(
            {
                "$and": [
                    document_scope_filter(payload.hub, user["_id"]),
                    {
                        "is_active": True,
                        "ingestion_status": "indexed",
                        "active_job_id": {"$ne": None},
                    },
                ]
            },
            {"filename": 1, "version": 1, "active_job_id": 1},
        )
    )
    if not documents:
        return {
            "answer": "The indexed documents do not contain enough information to answer that question.",
            "sources": [],
            "response_time_ms": round((time.perf_counter() - started) * 1000),
        }

    from backend.rag.embeddings import create_embedding
    from backend.rag.query_llm import query_llm
    from backend.rag.store_embedding_to_db import to_sparse_vector

    try:
        search_text = query_llm(question)
        qdrant = get_qdrant_client()
        query_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="ingestion_job_id",
                    match=models.MatchAny(
                        any=[str(document["active_job_id"]) for document in documents]
                    ),
                )
            ]
        )
        dense = qdrant.query_points(
            collection_name=get_settings().qdrant_collection,
            query=create_embedding(search_text),
            using="dense",
            query_filter=query_filter,
            with_payload=True,
            limit=5,
        ).points
        sparse = qdrant.query_points(
            collection_name=get_settings().qdrant_collection,
            query=to_sparse_vector(search_text, is_query=True),
            using="keywords",
            query_filter=query_filter,
            with_payload=True,
            limit=5,
        ).points
    except Exception as error:
        logger.warning("Assistant retrieval failed (%s)", type(error).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The assistant search service is unavailable. Please try again shortly.",
        ) from error

    document_by_id = {str(document["_id"]): document for document in documents}
    scores: dict[str, float] = {}
    found: dict[str, dict] = {}
    for ranking in (dense, sparse):
        for rank, point in enumerate(ranking, start=1):
            point_id = str(point.id)
            scores[point_id] = scores.get(point_id, 0) + 1 / (60 + rank)
            if point_id not in found:
                payload_data = point.payload or {}
                doc_id = payload_data.get("document_id")
                document = document_by_id.get(str(doc_id))
                if document and isinstance(payload_data.get("text"), str):
                    found[point_id] = {
                        "document_id": str(doc_id),
                        "filename": document["filename"],
                        "chunk_index": payload_data.get("chunk_index", 0),
                        "text": payload_data["text"],
                    }
    ordered = sorted(
        (point_id for point_id in scores if point_id in found),
        key=scores.get,
        reverse=True,
    )[:5]
    if not ordered:
        return {
            "answer": "The indexed documents do not contain enough information to answer that question.",
            "sources": [],
            "response_time_ms": round((time.perf_counter() - started) * 1000),
        }

    sources = []
    context_results = []
    for index, point_id in enumerate(ordered, start=1):
        item = found[point_id]
        source_id = f"S{index}"
        sources.append(
            {
                "source_id": source_id,
                "document_id": item["document_id"],
                "filename": item["filename"],
                "chunk_index": item["chunk_index"],
            }
        )
        context_results.append(
            {
                "score": scores[point_id],
                "item": f"[{source_id}]\n{item['text']}",
                "document_id": item["filename"],
                "chunk_index": item["chunk_index"],
            }
        )

    from backend.rag.build_context import build_context
    from backend.rag.generate_user_response import call_llm

    try:
        answer = call_llm(question, build_context(context_results))
    except Exception as error:
        logger.warning("Assistant generation failed (%s)", type(error).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The answer service is unavailable. Please try again shortly.",
        ) from error
    cited_ids = {f"S{match}" for match in re.findall(r"\[S(\d+)\]", answer)}
    valid_source_ids = {source["source_id"] for source in sources}
    if not cited_ids or not cited_ids.issubset(valid_source_ids):
        return {
            "answer": "The indexed documents do not contain enough information to answer that question.",
            "sources": [],
            "response_time_ms": round((time.perf_counter() - started) * 1000),
        }
    return {
        "answer": answer,
        "sources": [source for source in sources if source["source_id"] in cited_ids],
        "response_time_ms": round((time.perf_counter() - started) * 1000),
    }
