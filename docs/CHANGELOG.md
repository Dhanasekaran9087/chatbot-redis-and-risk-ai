# Changelog

All notable changes to the Agentic AI Framework are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [1.0.0] - 2024-11-29

### Added

#### Core Module
- `BaseAgent` abstract class with LangGraph state management
- `AgentConfig` for agent initialization configuration
- Lifecycle hooks: `on_create`, `on_initialize`, `on_message`, `on_task_start`, `on_task_complete`, `on_error`, `on_terminate`
- `AgentLifecycleManager` for dynamic agent management
- Parent-child relationship tracking with cascade termination policies
- `SpawnPermission` levels: `NONE`, `LIMITED`, `UNLIMITED`
- `CascadePolicy` options: `CASCADE_ALL`, `CASCADE_NONE`, `ORPHAN_ADOPT`
- `ResourceLimits` for controlling agent creation
- TTL (time-to-live) support for temporary agents
- `AgentRegistry` for agent discovery and lookup
- `AgentFactory` for creating agents from specifications
- `AgentPool` for agent pooling and reuse

#### Communication Module
- A2A (Agent-to-Agent) protocol implementation
- `A2AMessage` with full message schema
- Message types: `REQUEST`, `RESPONSE`, `INFORM`, `DELEGATE`, `BROADCAST`, `QUERY`, `SUBSCRIBE`, `UNSUBSCRIBE`
- `MessageBroker` with delivery guarantees
- Delivery modes: `AT_MOST_ONCE`, `AT_LEAST_ONCE`, `EXACTLY_ONCE`
- Priority-based message routing
- Message deduplication
- TTL and message expiration
- `MessageRouter` for capability-based routing
- `CommunicationManager` for simplified agent communication
- Dead letter queue for failed messages

#### Memory Module
- `MemoryEntry` model with importance and decay
- Memory types: `EPISODIC`, `SEMANTIC`, `WORKING`, `SHARED`, `PROCEDURAL`
- `SemanticMemory` for long-term knowledge storage
- `EpisodicMemory` for event-based memory
- `WorkingMemory` for short-term task context
- `SharedMemory` for inter-agent memory sharing
- `MemoryManager` for unified memory access
- `VectorStore` for embedding-based search
- Memory decay and consolidation
- Namespace isolation for shared memory

#### Orchestration Module
- `WorkflowEngine` for complex workflow execution
- `ExecutionGraphBuilder` for building execution graphs
- Sequential, parallel, and saga execution patterns
- `StateManager` for workflow state management
- `WorkflowCoordinator` for multi-agent coordination
- Compensation support for saga pattern
- Workflow checkpointing and recovery

#### Tools Module
- `Tool` decorator for tool definition
- `ToolParameter` for parameter specification
- `ToolResult` for standardized results
- `ToolRegistry` for tool discovery
- `ToolManager` for tool execution
- `Sandbox` for secure code execution
- Restricted imports and builtins
- Execution timeout and memory limits
- Built-in tools: calculator, text analysis, JSON validator

#### Security Module
- `AuthManager` for authentication and authorization
- Password hashing with sha256_crypt
- JWT token generation and verification
- Role-based access control (RBAC)
- Roles: `admin`, `developer`, `operator`, `viewer`
- Session management
- Agent tokens for service-to-service auth

#### Observability Module
- `AgenticLogger` for structured logging
- `Metrics` for performance monitoring
- `Tracer` for distributed tracing
- OpenTelemetry integration
- Counter, gauge, and histogram metrics

#### Recovery Module
- `RetryPolicy` with exponential backoff
- `CircuitBreaker` for fault tolerance
- `CheckpointManager` for state persistence
- `RecoveryManager` for coordinated recovery
- Time-travel debugging support

### Changed
- N/A (initial release)

### Deprecated
- N/A (initial release)

### Removed
- N/A (initial release)

### Fixed
- N/A (initial release)

### Security
- Sandbox execution prevents access to dangerous builtins
- JWT tokens expire after configurable duration
- Password hashing uses secure algorithms
- Role-based permissions enforce least privilege

---

## [0.9.0] - 2024-11-28

### Added
- Initial beta release
- Core agent infrastructure
- Basic communication protocol
- Memory system foundation

### Fixed
- MessageBroker async coroutine handling
- Memory ID type consistency
- Agent status transitions
- Pydantic compatibility issues

---

## [0.8.0] - 2024-11-27

### Added
- Alpha release for testing
- Basic agent lifecycle
- Simple message passing
- Initial test suite

---

## Upgrade Notes

### Upgrading to 1.0.0

This is the first stable release. If upgrading from pre-release versions:

1. **Memory Module**: `MemoryQuery` now uses `metadata` field (Dict) instead of individual filter fields
2. **Communication**: Empty payload `{}` is now allowed for REQUEST messages (previously required non-empty)
3. **Security**: Password hashing changed from bcrypt to sha256_crypt for compatibility
4. **Lifecycle**: Child agents are now automatically registered with lifecycle manager

### Breaking Changes in 1.0.0

- `MemoryQuery.metadata` changed from `Optional[Dict]` to `Dict` with default factory
- `MessageBroker.consume()` parameter `timeout_seconds` renamed to `timeout`
- Removed deprecated `entry_id` parameter (use `memory_id` instead)

---

## Version History Summary

| Version | Date | Status |
|---------|------|--------|
| 1.0.0 | 2024-11-29 | Stable |
| 0.9.0 | 2024-11-28 | Beta |
| 0.8.0 | 2024-11-27 | Alpha |

---

[← Back to Index](INDEX.md)
