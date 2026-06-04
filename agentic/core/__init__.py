"""Core framework components."""

from agentic.core.base_agent import AgentConfig, BaseAgent
from agentic.core.llm_manager import LLMManager, LLMProvider, get_llm_manager
from agentic.core.registry import AgentRegistry, get_registry
from agentic.core.types import (
    AgentCapability,
    AgentMetadata,
    AgentState,
    AgentStatus,
    HealthStatus,
    SecurityContext,
    SecurityLevel,
    TaskResult,
)

# Lifecycle management
from agentic.core.lifecycle_manager import (
    AgentLifecycleInfo,
    AgentLifecycleManager,
    CascadePolicy,
    CircularDependencyError,
    LifecycleManagerError,
    PermissionDenied,
    ResourceLimitExceeded,
    ResourceLimits,
    SpawnPermission,
    get_lifecycle_manager,
)
from agentic.core.agent_factory import (
    AgentFactory,
    AgentFactoryError,
    AgentSpecification,
    AgentTemplate,
    TemplateNotFoundError,
    get_agent_factory,
)
from agentic.core.agent_pool import (
    AgentPool,
    AgentPoolManager,
    PoolConfig,
    PooledAgent,
    get_pool_manager,
)

__all__ = [
    # Base components
    "BaseAgent",
    "AgentConfig",
    "AgentRegistry",
    "get_registry",
    "LLMManager",
    "LLMProvider",
    "get_llm_manager",
    # Types
    "AgentCapability",
    "AgentMetadata",
    "AgentState",
    "AgentStatus",
    "HealthStatus",
    "SecurityContext",
    "SecurityLevel",
    "TaskResult",
    # Lifecycle manager
    "AgentLifecycleManager",
    "AgentLifecycleInfo",
    "get_lifecycle_manager",
    "CascadePolicy",
    "SpawnPermission",
    "ResourceLimits",
    "LifecycleManagerError",
    "ResourceLimitExceeded",
    "PermissionDenied",
    "CircularDependencyError",
    # Agent factory
    "AgentFactory",
    "get_agent_factory",
    "AgentSpecification",
    "AgentTemplate",
    "AgentFactoryError",
    "TemplateNotFoundError",
    # Agent pool
    "AgentPool",
    "AgentPoolManager",
    "get_pool_manager",
    "PoolConfig",
    "PooledAgent",
]
