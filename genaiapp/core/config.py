"""
Configuration Settings
"""

import os
from typing import List
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Application settings"""
    
    # Server
    HOST:str="0.0.0.0"
    PORT:int=8989
    DEBUG:bool=True
    
    # CORS
    CORS_ORIGINS:List[str] = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://localhost:5173",
        "https://brillersys.net/",
        "http://localhost:8989",
    ]
    
    # OpenAI
    OPENAI_API_KEY:str=os.getenv("OPENAI_API_KEY", "")
        
    # Redis Configuration
    REDIS_URL:str=os.getenv("REDIS_URL", "redis://localhost:6379")
    REDIS_PREFIX:str="rag_chat:"
    REDIS_TTL_SECONDS:int=86400 * 7  # 7 days TTL for chat history
    ENABLE_REDIS:bool=True

    POSTGRES_URL:str=str(os.getenv("POSTGRES_URL", "postgresql+asyncpg://postgres:%24Tidelpark2026@localhost:5432/agentic_framework"))
    POSTGRES_POOL_SIZE:int=int(os.getenv("POSTGRES_POOL_SIZE", "5"))
    POSTGRES_MAX_OVERFLOW:int=int(os.getenv("POSTGRES_MAX_OVERFLOW", "10"))
    ENABLE_POSTGRES:bool=os.getenv("ENABLE_POSTGRES", "true").lower() == "true"
    
    # RAG Feature Toggles
    ENABLE_QUERY_REWRITING:bool=True
    ENABLE_HYDE:bool=True
    ENABLE_HYBRID_SEARCH:bool=True
    ENABLE_RERANKING:bool=False
    ENABLE_PARENT_CHILD:bool=True
    ENABLE_QUERY_EXPANSION:bool=True
    ENABLE_SYNTHESIS:bool=True
    
    # RAG Settings
    TOP_K:int=15
    MIN_RELEVANCE:float=0.0
    RERANK_TOP_K:int=5
    
    # LLM Settings
    LLM_MODEL:str="gpt-4o-mini"
    LLM_TEMPERATURE:float = 0.2
    LLM_MAX_TOKENS:int = 1000
    
    # Chunking
    CHUNK_SIZE:int=256
    CHUNK_OVERLAP:int=64
    PARENT_CHUNK_SIZE:int=1024
    CHILD_CHUNK_SIZE:int=256

    #workos SSO
    WORKOS_CLIENT_ID:str=os.getenv("WORKOS_CLIENT_ID", "")
    WORKOS_JWKS_URL:str=f"https://api.workos.com/user_management/{WORKOS_CLIENT_ID}/.well-known/jwks.json"


settings = Settings()