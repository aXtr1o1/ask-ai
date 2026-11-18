"""
Facility Management AI Chatbot — Main App
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging

from app.api.routes.app_endpoints import app_endpoints_router, run_startup_migrations
from app.services.chat_websocket_handler import chat_websocket_router
from app.voiceAgent_endpoint import voice_agent_router
from app.api.routes.asset_analytics_endpoint import asset_analytics_router
from app.api.advance.routes.router import advance_router
from app.api.routes.upload_source.Rest_api import api_source_router as source_upload_router
from app.api.advance_dynamic.routes.router import dynamic_advance_router
from app.services.dynamic_chat_websocket_handler import dynamic_chat_websocket_router
from app.api.routes.auth import auth_router
from app.api.routes.source import source_router
from app.services.schemabreakdown_handler import schemabreakdown_handler_router
from app.api.database.postgres_client import init_pool, close_pool

logging.basicConfig(
    level   = logging.INFO,
    format  = "%(asctime)s | %(name)s | %(levelname)s | %(message)s",
    datefmt = "%H:%M:%S",
)

logger = logging.getLogger("chatbot_app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_pool()
    logger.info("✅ PostgreSQL pool ready")
    await run_startup_migrations()
    yield
    close_pool()
    logger.info("✅ PostgreSQL pool closed")


chatbot_app = FastAPI(
    title="Facility Management AI Assistant",
    description="AI-powered chatbot for Assets, PPM, and BDM queries",
    version="3.0.0",
    lifespan=lifespan,
)

chatbot_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include the routers
chatbot_app.include_router(chat_websocket_router, prefix="/api", tags=["websocket"])
chatbot_app.include_router(app_endpoints_router, prefix="/api", tags=["api"])
chatbot_app.include_router(voice_agent_router, prefix="/api", tags=["voice_agent"])
chatbot_app.include_router(asset_analytics_router, prefix="/api", tags=["asset_analytics"])
chatbot_app.include_router(advance_router, prefix="/api", tags=["advance"])
chatbot_app.include_router(source_upload_router, prefix="/api", tags=["upload_source"])
chatbot_app.include_router(dynamic_advance_router, prefix="/api", tags=["dynamic_advance"])
chatbot_app.include_router(dynamic_chat_websocket_router, prefix="/api", tags=["dynamic_websocket"])
chatbot_app.include_router(auth_router, prefix="/api", tags=["auth"])
chatbot_app.include_router(source_router, prefix="/api", tags=["source"])
chatbot_app.include_router(schemabreakdown_handler_router, prefix="/api", tags=["schemabreakdown_handler"])
