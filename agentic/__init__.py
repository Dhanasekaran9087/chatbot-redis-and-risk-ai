"""
Agentic AI Framework - A Comprehensive Multi-Agent AI System.

This framework provides building blocks for creating intelligent multi-agent systems:
- Agents: Autonomous AI agents with configurable behaviors
- Memory: Episodic, semantic, working, and shared memory systems
- RAG: Document Q&A with vector stores and embeddings
- Communication: A2A protocol for agent-to-agent messaging
- Tools: Extensible tool system with sandboxing
- Orchestration: Workflow management and task distribution
- Security: Authentication, authorization, and rate limiting
- Observability: Logging, metrics, and tracing

Quick Start:
    >>> from src import BaseAgent, AgentConfig
    >>> from agentic.agents import SimpleAgent
    >>> agent = SimpleAgent(AgentConfig(name="my_agent", model="gpt-4"))
    >>> await agent.initialize()

For RAG:
    >>> from agentic.memory import RAGPipeline, create_rag_pipeline
    >>> rag = await create_rag_pipeline(embedding_provider="openai")
    >>> await rag.ingest_file("document.txt")
    >>> response = await rag.query("What is this about?")
"""

__version__ = "1.0.0"
__author__ = "Brillersys"

# Core agent components (from agentic.core)
from agentic.core import (
    # Base agent
    BaseAgent,
    AgentConfig,
    AgentRegistry,
    get_registry,
    # LLM
    LLMManager,
    LLMProvider,
    get_llm_manager,
    # Types
    AgentCapability,
    AgentMetadata,
    AgentState,
    AgentStatus,
    HealthStatus,
    SecurityContext,
    SecurityLevel,
    TaskResult,
    # Lifecycle
    AgentLifecycleManager,
    AgentLifecycleInfo,
    get_lifecycle_manager,
    CascadePolicy,
    SpawnPermission,
    ResourceLimits,
    # Factory
    AgentFactory,
    get_agent_factory,
    AgentSpecification,
    AgentTemplate,
    # Pool
    AgentPool,
    AgentPoolManager,
    get_pool_manager,
    PoolConfig,
    PooledAgent,
)

# Memory system
from agentic.memory import (
    # Core memory types
    BaseMemory,
    MemoryEntry,
    MemoryType,
    MemoryImportance,
    MemoryQuery,
    MemorySearchResult,
    EpisodicMemory,
    SemanticMemory,
    WorkingMemory,
    SharedMemory,
    MemoryManager,
    # Memory factories
    create_working_memory,
    create_shared_memory,
    create_semantic_memory,
    create_episodic_memory,
    create_all_memories,
    # RAG components
    RAGPipeline,
    RAGConfig,
    RAGResponse,
    RetrievedContext,
    DocumentQA,
    create_rag_pipeline,
    # Embeddings
    BaseEmbeddingModel,
    EmbeddingConfig,
    OpenAIEmbedding,
    HuggingFaceEmbedding,
    CohereEmbedding,
    MockEmbedding,
    create_embedding_model,
    # Vector stores
    BaseVectorStore,
    VectorStoreConfig,
    VectorSearchResult,
    create_vector_store,
    # Chunking
    Chunk,
    ChunkerConfig,
    BaseChunker,
    FixedSizeChunker,
    SentenceChunker,
    RecursiveChunker,
    ParagraphChunker,
    create_chunker,
    chunk_text,
)

# Communication
from agentic.communication import (
    A2AMessage,
    MessageType,
    AgentIdentifier,
    AgentCapabilityAdvertisement,
    TaskDelegationRequest,
    TaskDelegationResponse,
    CommunicationContract,
    MessageRouter,
    DeadLetterMessage,
    MessageDeliveryReceipt,
    MessageBus,
    get_message_bus,
    MessageBroker,
    DeliveryMode,
    MessageStatus,
    CommunicationManager,
    get_communication_manager,
)

# Tools
from agentic.tools import (
    BaseTool,
    ToolMetadata,
    ToolCategory,
    ToolPermission,
    ToolParameterDefinition,
    ParameterType,
    ToolExecutionContext,
    ToolExecutionResult,
    ToolExecutionStatus,
    ToolRegistry,
    ToolNotFoundError,
    get_tool_registry,
    ToolManager,
    get_tool_manager,
    Sandbox,
    SandboxConfig,
    SandboxExecutionResult,
    get_builtin_tools,
)

# Orchestration
from agentic.orchestration import (
    ExecutionGraph,
    ExecutionGraphBuilder,
    GraphNode,
    GraphEdge,
    StateManager,
    StateStatus,
    WorkflowState,
    HierarchicalState,
    WorkflowEngine,
    WorkflowDefinition,
    WorkflowExecution,
    WorkflowPattern,
    HumanTask,
    WorkflowCoordinator,
)

# Security
from agentic.security.auth_manager import (
    AuthManager,
    get_auth_manager,
    Permission,
    Role,
    User,
    Token,
    Session,
)

# Observability
from agentic.observability.logger import (
    AgenticLogger,
    LogContext,
    get_log_context,
    configure_logging,
    get_logger,
)
from agentic.observability.metrics import AgenticMetrics, get_metrics
from agentic.observability.tracer import AgenticTracer, get_tracer

__all__ = [
    # Version
    "__version__",
    # Core agents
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
    # Lifecycle
    "AgentLifecycleManager",
    "AgentLifecycleInfo",
    "get_lifecycle_manager",
    "CascadePolicy",
    "SpawnPermission",
    "ResourceLimits",
    # Factory
    "AgentFactory",
    "get_agent_factory",
    "AgentSpecification",
    "AgentTemplate",
    # Pool
    "AgentPool",
    "AgentPoolManager",
    "get_pool_manager",
    "PoolConfig",
    "PooledAgent",
    # Memory core
    "BaseMemory",
    "MemoryEntry",
    "MemoryType",
    "MemoryImportance",
    "MemoryQuery",
    "MemorySearchResult",
    "EpisodicMemory",
    "SemanticMemory",
    "WorkingMemory",
    "SharedMemory",
    "MemoryManager",
    # Memory factories
    "create_working_memory",
    "create_shared_memory",
    "create_semantic_memory",
    "create_episodic_memory",
    "create_all_memories",
    # RAG
    "RAGPipeline",
    "RAGConfig",
    "RAGResponse",
    "RetrievedContext",
    "DocumentQA",
    "create_rag_pipeline",
    # Embeddings
    "BaseEmbeddingModel",
    "EmbeddingConfig",
    "OpenAIEmbedding",
    "HuggingFaceEmbedding",
    "CohereEmbedding",
    "MockEmbedding",
    "create_embedding_model",
    # Vector stores
    "BaseVectorStore",
    "VectorStoreConfig",
    "VectorSearchResult",
    "create_vector_store",
    # Chunking
    "Chunk",
    "ChunkerConfig",
    "BaseChunker",
    "FixedSizeChunker",
    "SentenceChunker",
    "RecursiveChunker",
    "ParagraphChunker",
    "create_chunker",
    "chunk_text",
    # Communication
    "A2AMessage",
    "MessageType",
    "AgentIdentifier",
    "AgentCapabilityAdvertisement",
    "TaskDelegationRequest",
    "TaskDelegationResponse",
    "CommunicationContract",
    "MessageRouter",
    "DeadLetterMessage",
    "MessageDeliveryReceipt",
    "MessageBus",
    "get_message_bus",
    "MessageBroker",
    "DeliveryMode",
    "MessageStatus",
    "CommunicationManager",
    "get_communication_manager",
    # Tools
    "BaseTool",
    "ToolMetadata",
    "ToolCategory",
    "ToolPermission",
    "ToolParameterDefinition",
    "ParameterType",
    "ToolExecutionContext",
    "ToolExecutionResult",
    "ToolExecutionStatus",
    "ToolRegistry",
    "ToolNotFoundError",
    "get_tool_registry",
    "ToolManager",
    "get_tool_manager",
    "Sandbox",
    "SandboxConfig",
    "SandboxExecutionResult",
    "get_builtin_tools",
    # Orchestration
    "ExecutionGraph",
    "ExecutionGraphBuilder",
    "GraphNode",
    "GraphEdge",
    "StateManager",
    "StateStatus",
    "WorkflowState",
    "HierarchicalState",
    "WorkflowEngine",
    "WorkflowDefinition",
    "WorkflowExecution",
    "WorkflowPattern",
    "HumanTask",
    "WorkflowCoordinator",
    # Security
    "AuthManager",
    "get_auth_manager",
    "Permission",
    "Role",
    "User",
    "Token",
    "Session",
    # Observability
    "AgenticLogger",
    "LogContext",
    "get_log_context",
    "configure_logging",
    "get_logger",
    "AgenticMetrics",
    "get_metrics",
    "AgenticTracer",
    "get_tracer",
]
