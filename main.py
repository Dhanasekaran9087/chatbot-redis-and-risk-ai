"""
FastAPI Application Entry Point
"""

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from genaiapp.database.db import init_db

from genaiapp.api import router
from genaiapp.core.config import settings
from genaiapp.services.chatbot_service.service import rag_service,redis_backend_service,postgres_backend_service
from genaiapp.utils.logger import get_logger
logger = get_logger(__name__)

def create_app() -> FastAPI:
    """Create and configure FastAPI application"""
    app = FastAPI(
        title="RAG Chatbot API",
        version="1.0.0"
    )
    
    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Register routes
    app.include_router(router)
    
    @app.on_event("startup")
    async def startup_event():
        """Initialize RAG on startup"""
        print("\n" + "="*60)
        print(" Starting Advanced RAG FastAPI Server")
        print("="*60)
        #LAst CMD
        # Initialize Redis Backend new line 
        await redis_backend_service.initialize()

        # Initialize PostgreSQL Backend - NEW
        await postgres_backend_service.initialize()
        #LAst CMD

        logger.info("Features enabled:")
        logger.info(f"Query Rewriting: {settings.ENABLE_QUERY_REWRITING}")
        logger.info(f"HyDE: {settings.ENABLE_HYDE}")
        logger.info(f"Hybrid Search: {settings.ENABLE_HYBRID_SEARCH}")
        logger.info(f"Re-ranking: {settings.ENABLE_RERANKING}")
        logger.info(f"Parent-Child: {settings.ENABLE_PARENT_CHILD}")
        logger.info(f"Query Expansion: {settings.ENABLE_QUERY_EXPANSION}")
        logger.info(f"Synthesis: {settings.ENABLE_SYNTHESIS}")
        logger.info(f"Redis Backend: {settings.ENABLE_REDIS}")
        logger.info(f"PostgreSQL Backend: {settings.ENABLE_POSTGRES}")
        print("Features enabled:")
        print(f"   Query Rewriting: {settings.ENABLE_QUERY_REWRITING}")
        print(f"   HyDE: {settings.ENABLE_HYDE}")
        print(f"   Hybrid Search: {settings.ENABLE_HYBRID_SEARCH}")
        print(f"   Re-ranking: {settings.ENABLE_RERANKING}")
        print(f"   Parent-Child: {settings.ENABLE_PARENT_CHILD}")
        print(f"   Query Expansion: {settings.ENABLE_QUERY_EXPANSION}")
        print(f"   Synthesis: {settings.ENABLE_SYNTHESIS}")
        print(f"  ✓ Redis Backend: {settings.ENABLE_REDIS}")#new line
        print(f"  ✓ PostgreSQL Backend: {settings.ENABLE_POSTGRES}")  # NEW Code
        print("="*60)
        print(f"Server: http://localhost:{settings.PORT}")
        print(f"Docs: http://localhost:{settings.PORT}/docs")
        print(f"Health: http://localhost:{settings.PORT}/health")
        print("="*60 + "\n")
         # Initialize database tables
        await init_db()
        await rag_service.initialize()
  
    # Shutdown event
    #--------------------------------------------------------------
    # Cleanup resources on shutdown New line
    #--------------------------------------------------------------
     #LAst CMD
    @app.on_event("shutdown")
    async def shutdown_event():
        """Cleanup on shutdown"""
        print("\n Shutting down services...")
        await redis_backend_service.shutdown()
        await postgres_backend_service.shutdown()  # NEW Code
        print("✓ Services stopped\n")
    #LAst CMD
    @app.get("/")
    async def root():
        """Root endpoint"""
        #LAst CMD
        redis_stats = await redis_backend_service.get_statistics()
        postgres_stats = await postgres_backend_service.get_statistics()  # NEW code
        #LAst CMD
        return {
            "status": "healthy",
            "service": "RAG Chatbot API",
            "version": "1.0.0",
            "rag_ready": rag_service.is_ready,
            "redis": redis_stats,  #LAst CMD       
            "postgres": postgres_stats,  # #LAst CMD

        }
    
    return app


app = create_app()


if __name__ == "__main__":
    uvicorn.run(
        "genaiapp.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG
    )