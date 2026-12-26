from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import check_database_connection
from app.core.exceptions import AppException, app_exception_handler
from app.core.logging import configure_logging
from app.core.redis import check_redis_connection
from app.integrations.supabase_client import check_supabase_connection
from app.modules.admin.router import router as admin_router
from app.modules.agreements.router import router as agreements_router
from app.modules.ai.router import router as ai_router
from app.modules.analytics.router import router as analytics_router
from app.modules.applications.router import router as applications_router
from app.modules.auth.router import router as auth_router
from app.modules.deposits.router import router as deposits_router
from app.modules.enquiries.router import router as enquiries_router
from app.modules.inspections.router import router as inspections_router
from app.modules.landlord.router import router as landlord_router
from app.modules.listings.router import router as listings_router
from app.modules.maintenance.router import router as maintenance_router
from app.modules.messaging.router import router as messaging_router
from app.modules.notifications.router import router as notifications_router
from app.modules.payments.router import router as payments_router
from app.modules.properties.router import router as properties_router
from app.modules.saved_listings.router import router as saved_listings_router
from app.modules.settlements.router import router as settlements_router
from app.modules.tenancies.router import router as tenancies_router
from app.modules.users.router import router as users_router
from app.modules.visits.router import router as visits_router

settings = get_settings()
configure_logging(debug=settings.DEBUG)


def create_app() -> FastAPI:
    """Create and configure the RentSafe FastAPI application."""
    application = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        description="RentSafe — End-to-end rental lifecycle management platform for India.",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    cors_origins = [
        origin.strip()
        for origin in settings.FRONTEND_URL.split(",")
        if origin.strip()
    ]

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.add_exception_handler(AppException, app_exception_handler)

    @application.get("/", tags=["Health"])
    def root() -> dict:
        return {
            "app": settings.APP_NAME,
            "status": "ok",
            "docs": "/docs",
            "health": "/api/v1/health",
        }
    application.include_router(auth_router)
    application.include_router(users_router)
    application.include_router(properties_router)
    application.include_router(listings_router)
    application.include_router(saved_listings_router)
    application.include_router(enquiries_router)
    application.include_router(messaging_router)
    application.include_router(visits_router)
    application.include_router(applications_router)
    application.include_router(agreements_router)
    application.include_router(tenancies_router)
    application.include_router(inspections_router)
    application.include_router(payments_router)
    application.include_router(deposits_router)
    application.include_router(settlements_router)
    application.include_router(maintenance_router)
    application.include_router(notifications_router)
    application.include_router(analytics_router)
    application.include_router(admin_router)
    application.include_router(landlord_router)
    application.include_router(ai_router)

    @application.get("/api/v1/health", tags=["Health"])
    def health_check() -> dict:
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "environment": settings.APP_ENV,
        }

    @application.get("/api/v1/health/db", tags=["Health"])
    def database_health_check() -> dict:
        ok, error = check_database_connection()
        return {
            "status": "ok" if ok else "degraded",
            "database": "connected" if ok else "unavailable",
            "error": error,
        }

    @application.get("/api/v1/health/redis", tags=["Health"])
    def redis_health_check() -> dict:
        ok, error = check_redis_connection()
        return {
            "status": "ok" if ok else "degraded",
            "redis": "connected" if ok else "unavailable",
            "error": error,
        }

    @application.get("/api/v1/health/supabase", tags=["Health"])
    def supabase_health_check() -> dict:
        ok, error = check_supabase_connection()
        return {
            "status": "ok" if ok else "degraded",
            "supabase": "connected" if ok else "unavailable",
            "error": error,
        }

    return application


app = create_app()
