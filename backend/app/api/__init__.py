from fastapi import APIRouter

from backend.app.api.account_approvals import router as account_approvals_router
from backend.app.api.auth import router as auth_router
from backend.app.api.chat import router as chat_router
from backend.app.api.documents import router as documents_router
from backend.app.api.feedback import router as feedback_router
from backend.app.api.health import router as health_router
from backend.app.api.ingestion import router as ingestion_router
from backend.app.api.support import router as support_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(account_approvals_router)
api_router.include_router(documents_router)
api_router.include_router(ingestion_router)
api_router.include_router(health_router)
api_router.include_router(chat_router)
api_router.include_router(feedback_router)
api_router.include_router(support_router)
