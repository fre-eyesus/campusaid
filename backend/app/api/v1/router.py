from fastapi import APIRouter

from app.api.v1 import health
from app.modules.auth.router import router as auth_router
from app.modules.conversations.router import router as conversations_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.documents.router import public_router as passages_router
from app.modules.documents.router import router as documents_router
from app.modules.notifications.router import router as notifications_router
from app.modules.requests.router import router as requests_router
from app.modules.requests.types_router import router as request_types_router
from app.modules.users.admin_router import router as admin_router
from app.modules.users.router import router as users_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(notifications_router)
api_router.include_router(request_types_router)
api_router.include_router(admin_router)
api_router.include_router(documents_router)
api_router.include_router(passages_router)
api_router.include_router(conversations_router)
api_router.include_router(requests_router)
api_router.include_router(dashboard_router)
