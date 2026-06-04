"""
Configuration management for the agentic AI framework.
Supports environment-based configuration with validation.
"""

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    """Deployment environment."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TEST = "test"


class LogLevel(str, Enum):
    """Logging levels."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class VectorStore(str, Enum):
    """Supported vector stores."""

    CHROMA = "chroma"
    QDRANT = "qdrant"
    PINECONE = "pinecone"
    WEAVIATE = "weaviate"


class Settings(BaseSettings):
    """Main configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Environment
    environment: Environment = Field(default=Environment.DEVELOPMENT)
    debug: bool = Field(default=False)
    log_level: LogLevel = Field(default=LogLevel.INFO)

    # Application
    app_name: str = Field(default="agentic-ai-framework")
    app_version: str = Field(default="0.1.0")
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    api_workers: int = Field(default=4)

    # Security
    secret_key: str = Field(default="change-me-in-production")
    jwt_algorithm: str = Field(default="HS256")
    jwt_expiration_minutes: int = Field(default=60)
    encryption_key: Optional[str] = Field(default=None)
    vault_url: Optional[str] = Field(default=None)
    vault_token: Optional[str] = Field(default=None)

    # Database
    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_user: str = Field(default="postgres")
    postgres_password: str = Field(default="postgres")
    postgres_db: str = Field(default="agentic_framework")

    @property
    def postgres_url(self) -> str:
        """Construct PostgreSQL connection URL."""
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # Redis
    redis_host: str = Field(default="localhost")
    redis_port: int = Field(default=6379)
    redis_db: int = Field(default=0)
    redis_password: Optional[str] = Field(default=None)

    @property
    def redis_url(self) -> str:
        """Construct Redis connection URL."""
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    # Neo4j (Knowledge Graph)
    neo4j_uri: str = Field(default="bolt://localhost:7687")
    neo4j_user: str = Field(default="neo4j")
    neo4j_password: str = Field(default="password")

    # Vector Store
    vector_store_type: VectorStore = Field(default=VectorStore.CHROMA)
    vector_store_path: str = Field(default="./data/vector_store")

    # Qdrant
    qdrant_host: Optional[str] = Field(default="localhost")
    qdrant_port: Optional[int] = Field(default=6333)

    # Pinecone
    pinecone_api_key: Optional[str] = Field(default=None)
    pinecone_environment: Optional[str] = Field(default=None)

    # Weaviate
    weaviate_url: Optional[str] = Field(default="http://localhost:8080")

    # LLM Configuration
    openai_api_key: Optional[str] = Field(default=None)
    anthropic_api_key: Optional[str] = Field(default=None)
    default_llm_provider: str = Field(default="openai")
    default_model: str = Field(default="gpt-4-turbo-preview")
    fallback_models: List[str] = Field(default_factory=lambda: ["gpt-3.5-turbo"])
    max_tokens: int = Field(default=4096)
    temperature: float = Field(default=0.7)
    request_timeout: int = Field(default=60)

    # A2A Protocol
    a2a_version: str = Field(default="1.0")
    message_ttl_seconds: int = Field(default=3600)
    max_message_size_bytes: int = Field(default=1048576)  # 1MB
    enable_message_encryption: bool = Field(default=True)
    dead_letter_queue_enabled: bool = Field(default=True)

    # Checkpoint & Recovery
    checkpoint_interval_seconds: int = Field(default=300)  # 5 minutes
    checkpoint_storage: str = Field(default="redis")  # redis, postgres, file
    checkpoint_retention_days: int = Field(default=30)
    auto_recovery_enabled: bool = Field(default=True)
    max_recovery_attempts: int = Field(default=3)

    # Retry Policy
    retry_max_attempts: int = Field(default=3)
    retry_initial_delay_seconds: float = Field(default=1.0)
    retry_max_delay_seconds: float = Field(default=60.0)
    retry_exponential_base: float = Field(default=2.0)
    circuit_breaker_threshold: int = Field(default=5)
    circuit_breaker_timeout_seconds: int = Field(default=60)

    # Observability
    enable_tracing: bool = Field(default=True)
    enable_metrics: bool = Field(default=True)
    otlp_endpoint: Optional[str] = Field(default="http://localhost:4317")
    prometheus_port: int = Field(default=9090)
    jaeger_endpoint: Optional[str] = Field(default="http://localhost:14268/api/traces")

    # Agent Configuration
    agent_heartbeat_interval_seconds: int = Field(default=30)
    agent_health_check_timeout_seconds: int = Field(default=5)
    agent_max_concurrent_tasks: int = Field(default=10)
    agent_graceful_shutdown_timeout_seconds: int = Field(default=30)

    # Memory Configuration
    working_memory_size: int = Field(default=10)
    episodic_memory_ttl_days: int = Field(default=90)
    semantic_memory_consolidation_interval_hours: int = Field(default=24)
    shared_memory_sync_interval_seconds: int = Field(default=60)

    # Memory Storage Backends
    # Options: "memory" (in-memory), "redis", "postgres"
    working_memory_backend: str = Field(default="redis")
    shared_memory_backend: str = Field(default="redis")
    semantic_memory_backend: str = Field(default="postgres")
    episodic_memory_backend: str = Field(default="postgres")

    # Redis memory settings
    redis_memory_prefix: str = Field(default="memory:")
    redis_memory_ttl_seconds: Optional[int] = Field(default=None)

    # PostgreSQL memory settings
    postgres_memory_pool_size: int = Field(default=5)
    postgres_memory_max_overflow: int = Field(default=10)

    # Time Travel Debugging
    time_travel_enabled: bool = Field(default=True)
    time_travel_storage: str = Field(default="postgres")
    time_travel_retention_days: int = Field(default=90)
    snapshot_on_every_decision: bool = Field(default=True)

    # Feature Flags
    enable_knowledge_graph: bool = Field(default=True)
    enable_hot_standby: bool = Field(default=False)
    enable_load_balancing: bool = Field(default=True)
    enable_graphql: bool = Field(default=True)

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: Environment) -> Environment:
        """Validate environment setting."""
        if v == Environment.PRODUCTION:
            # Add production-specific validations
            pass
        return v

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, v: str, info: Any) -> str:
        """Validate secret key in production."""
        if info.data.get("environment") == Environment.PRODUCTION:
            if v == "change-me-in-production":
                raise ValueError("Secret key must be changed in production")
        return v

    def get_feature_flag(self, flag_name: str) -> bool:
        """Get feature flag value."""
        return getattr(self, f"enable_{flag_name}", False)

    def to_dict(self) -> Dict[str, Any]:
        """Convert settings to dictionary."""
        return self.model_dump()


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get the global settings instance."""
    return settings
