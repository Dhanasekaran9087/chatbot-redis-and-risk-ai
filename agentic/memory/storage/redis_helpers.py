"""
Redis Helper Functions for RAG Chatbot
Place this file in: agentic/memory/storage/redis_helpers.py
"""

import os
from datetime import datetime
from typing import List, Optional, Dict, Any
from dotenv import load_dotenv

load_dotenv()

# Import Redis Backend
from agentic.memory.storage.redis_backend import RedisBackend
from agentic.memory.storage.base import StorageConfig, StoredEntry

# Global Redis instance
redis_backend: Optional[RedisBackend] = None


async def initialize_redis_backend() -> Optional[RedisBackend]:
    """Initialize Redis backend for conversation memory"""
    global redis_backend
    
    print(" Initializing Redis Backend...")
    
    try:
        # Configure Redis from environment variables
        redis_config = StorageConfig(
            redis_url=os.getenv("REDIS_URL", "redis://localhost:6379"),
            redis_prefix=os.getenv("REDIS_PREFIX", "rag_chat:"),
            redis_ttl_seconds=int(os.getenv("REDIS_TTL_SECONDS", "604800")),
        )
        
        redis_backend = RedisBackend(config=redis_config)
        await redis_backend.initialize()
        
        # Health check
        if await redis_backend.health_check():
            stats = await redis_backend.get_statistics()
            print(f"Redis Backend Connected!")
            print(f" Redis Stats: {stats.get('total_entries', 0)} entries stored")
            return redis_backend
        else:
            print("  Redis health check failed")
            redis_backend = None
            return None
            
    except Exception as e:
        print(f" Redis Backend Failed: {e}")
        print("Continuing without Redis (in-memory mode)")
        redis_backend = None
        return None


async def shutdown_redis_backend():
    """Shutdown Redis connection gracefully"""
    global redis_backend
    if redis_backend:
        await redis_backend.shutdown()
        redis_backend = None
        print(" Redis Backend shutdown complete")


async def store_message(
    session_id: str,
    role: str,
    content: str,
    sources: Optional[List[dict]] = None,
    metadata: Optional[dict] = None
) -> bool:
    """Store a conversation message in Redis"""
    if not redis_backend:
        return False
    
    try:
        # Create unique message ID with timestamp
        message_id = f"{session_id}_{datetime.now().timestamp()}"
        
        # Prepare metadata
        msg_metadata = {
            "role": role,
            "sources": sources or [],
            "timestamp": datetime.now().isoformat(),
            **(metadata or {})
        }
        
        # Create StoredEntry
        entry = StoredEntry(
            id=message_id,
            agent_id=session_id,
            memory_type="conversation",
            content=content,
            metadata=msg_metadata,
            tags=[role, "chat_history"],
            relevance_score=1.0,
        )
        
        success = await redis_backend.store(entry)
        if success:
            print(f" Stored {role} message for session {session_id}")
        return success
        
    except Exception as e:
        print(f" Error storing message: {e}")
        return False


async def get_conversation_history(
    session_id: str,
    limit: int = 10
) -> List[dict]:
    """Retrieve conversation history from Redis"""
    if not redis_backend:
        return []
    
    try:
        entries = await redis_backend.list_entries(
            agent_id=session_id,
            memory_type="conversation",
            limit=limit
        )
        
        # Convert to chat message format (oldest first)
        messages = []
        for entry in reversed(entries):
            messages.append({
                "role": entry.metadata.get("role", "user"),
                "content": entry.content,
                "timestamp": entry.metadata.get("timestamp"),
                "sources": entry.metadata.get("sources", [])
            })
        
        return messages
        
    except Exception as e:
        print(f" Error retrieving history: {e}")
        return []


async def search_relevant_context(
    session_id: str,
    current_query: str,
    limit: int = 5
) -> str:
    """Search for relevant past conversation context"""
    if not redis_backend:
        return ""
    
    try:
        # Search for relevant past conversations
        relevant_entries = await redis_backend.search(
            query=current_query,
            agent_id=session_id,
            memory_type="conversation",
            limit=limit,
            # min_relevance=0.3
            min_relevance=0.4
        )
        print(f"333ds {len(relevant_entries)} entries")
        if not relevant_entries:
            return ""
        
        # Build context string
        context_parts = []
        for entry in relevant_entries:
            role = entry.metadata.get("role", "unknown")
            context_parts.append(f"[Previous {role}]: {entry.content}")
        
        context_str = "\n".join(context_parts)
        return context_str
        
    except Exception as e:
        print(f" Error getting context: {e}")
        return ""


async def store_session_metadata(
    session_id: str,
    metadata: dict
) -> bool:
    """Store session-level metadata (uploaded files, settings, etc.)"""
    if not redis_backend:
        return False
    
    try:
        entry = StoredEntry(
            id=f"session_meta_{session_id}",
            agent_id=session_id,
            memory_type="session_metadata",
            content=str(metadata),
            metadata=metadata,
            tags=["session", "metadata"],
            relevance_score=1.0,
        )
        
        return await redis_backend.store(entry)
        
    except Exception as e:
        print(f" Error storing session metadata: {e}")
        return False


async def get_session_metadata(session_id: str) -> dict:
    """Get session metadata"""
    if not redis_backend:
        return {}
    
    try:
        entry = await redis_backend.retrieve(f"session_meta_{session_id}")
        return entry.metadata if entry else {}
        
    except Exception as e:
        print(f" Error getting session metadata: {e}")
        return {}


async def update_session_files(
    session_id: str,
    filename: str,
    file_size: int
) -> bool:
    """Update session metadata with new uploaded file"""
    try:
        # Get existing metadata
        metadata = await get_session_metadata(session_id)
        
        # Initialize uploaded_files list if not exists
        if "uploaded_files" not in metadata:
            metadata["uploaded_files"] = []
        
        # Add new file
        metadata["uploaded_files"].append({
            "filename": filename,
            "size": file_size,
            "uploaded_at": datetime.now().isoformat()
        })
        
        # Store updated metadata
        return await store_session_metadata(session_id, metadata)
        
    except Exception as e:
        print(f" Error updating session files: {e}")
        return False


async def clear_session_data(session_id: str) -> int:
    """Clear all data for a session"""
    if not redis_backend:
        return 0
    
    try:
        # Clear conversation messages
        count = await redis_backend.clear(
            agent_id=session_id,
            memory_type="conversation"
        )
        
        # Clear session metadata
        await redis_backend.delete(f"session_meta_{session_id}")
        
        print(f" Cleared {count} messages for session {session_id}")
        return count
        
    except Exception as e:
        print(f" Error clearing session: {e}")
        return 0


async def get_message_count(session_id: str) -> int:
    """Get total message count for a session"""
    if not redis_backend:
        return 0
    
    try:
        return await redis_backend.count(
            agent_id=session_id,
            memory_type="conversation"
        )
    except Exception as e:
        print(f" Error getting message count: {e}")
        return 0


async def get_redis_statistics() -> Dict[str, Any]:
    """Get Redis statistics"""
    if not redis_backend:
        return {
            "backend": "redis",
            "initialized": False,
            "status": "not_connected"
        }
    
    try:
        return await redis_backend.get_statistics()
    except Exception as e:
        return {
            "backend": "redis",
            "initialized": False,
            "error": str(e)
        }


async def health_check() -> bool:
    """Check if Redis backend is healthy"""
    if not redis_backend:
        return False
    
    try:
        return await redis_backend.health_check()
    except Exception:
        return False


def is_redis_available() -> bool:
    """Check if Redis backend is available"""
    return redis_backend is not None