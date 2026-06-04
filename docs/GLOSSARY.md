# Glossary

Definitions of key terms and concepts used in the Agentic AI Framework.

---

## A

### A2A Protocol
**Agent-to-Agent Protocol** - The standardized communication protocol for inter-agent messaging. Defines message formats, types, and delivery semantics.

### Agent
An autonomous software entity that can perceive its environment, make decisions, and take actions to achieve goals. In this framework, all agents inherit from `BaseAgent`.

### Agent Capability
A specific skill or function an agent can perform. Used for capability-based routing and agent discovery. Examples: `nlp`, `classification`, `data_processing`.

### Agent Factory
A component that creates agents from specifications. Supports registration of agent types and dynamic instantiation.

### Agent Pool
A collection of pre-initialized agents available for task execution. Provides agent reuse and resource optimization.

### Agent Registry
A central directory of all active agents. Enables agent discovery by ID, type, or capability.

### Agent Status
The current state of an agent in its lifecycle:
- `CREATED` - Just instantiated
- `INITIALIZING` - Setting up resources
- `READY` - Prepared to accept tasks
- `IDLE` - Waiting for work
- `RUNNING` - Processing a task
- `PAUSED` - Temporarily suspended
- `TERMINATING` - Shutting down
- `TERMINATED` - Fully stopped
- `ERROR` - In error state

---

## B

### BaseAgent
The abstract base class that all agents must inherit from. Provides core functionality including state management, lifecycle hooks, and message handling.

### Broadcast Message
A message sent to multiple agents simultaneously, typically based on subscription or capability.

---

## C

### Capability-Based Routing
Message routing based on agent capabilities rather than explicit addresses. The router finds agents with required capabilities.

### Cascade Policy
Defines behavior when a parent agent terminates:
- `CASCADE_ALL` - Terminate all children
- `CASCADE_NONE` - Leave children running (orphan)
- `ORPHAN_ADOPT` - Reassign to grandparent

### Checkpoint
A saved snapshot of agent or workflow state that can be restored for recovery or time-travel debugging.

### Circuit Breaker
A fault tolerance pattern that prevents repeated calls to a failing service. Opens after threshold failures and closes after recovery period.

### Communication Manager
High-level interface for agent communication. Abstracts message broker and router complexity.

### Compensation
A rollback action in the saga pattern. Executed when a workflow step fails to undo previous successful steps.

### Conversation ID
A UUID that groups related messages in a conversation thread for tracking and correlation.

---

## D

### Dead Letter Queue (DLQ)
A queue for messages that couldn't be delivered after all retry attempts. Used for debugging and manual intervention.

### Decay Rate
The rate at which a memory's strength decreases over time. Used in memory consolidation.

### Delivery Mode
Message delivery guarantee level:
- `AT_MOST_ONCE` - Fire and forget
- `AT_LEAST_ONCE` - Retry until acknowledged
- `EXACTLY_ONCE` - Deduplication + acknowledgment

---

## E

### Embedding
A vector representation of text content used for semantic similarity search in memory systems.

### Entry Point
The starting node of an execution graph or workflow.

### Episodic Memory
Memory type for storing event-based experiences with temporal ordering. "What happened and when."

### Execution Graph
A directed graph defining the flow of a workflow, including nodes (tasks) and edges (transitions).

### Exit Point
A terminal node in an execution graph where workflow execution completes.

---

## F

### Family Tree
The hierarchical structure of parent-child relationships between agents.

---

## H

### Health Status
An assessment of agent health based on metrics like error rate, response time, and resource usage.

### Hook
A callback function registered to execute at specific lifecycle events (e.g., `on_message`, `on_error`).

---

## I

### Importance Level
A classification of memory significance:
- `LOW` - Routine information
- `MEDIUM` - Standard importance
- `HIGH` - Important information
- `CRITICAL` - Must not be forgotten

---

## J

### JWT (JSON Web Token)
A token format used for authentication and authorization. Contains encoded claims about the user or agent.

---

## L

### LangGraph
A library for building stateful, multi-agent applications. Used in this framework for agent state management.

### Lifecycle Hook
See [Hook](#hook).

### Lifecycle Manager
Component that manages agent creation, termination, relationships, and resource limits.

---

## M

### Memory Consolidation
The process of transferring important memories from working memory to long-term storage.

### Memory Entry
A single unit of stored memory containing content, metadata, importance, and temporal information.

### Memory Manager
Unified interface for accessing different memory types (episodic, semantic, working, shared).

### Memory Query
A specification for retrieving memories, including filters for type, relevance, time range, and tags.

### Memory Type
Classification of memory:
- `EPISODIC` - Event-based
- `SEMANTIC` - Knowledge/facts
- `WORKING` - Short-term context
- `SHARED` - Inter-agent memory
- `PROCEDURAL` - How-to knowledge

### Message Broker
Component responsible for message queuing, delivery, and acknowledgment between agents.

### Message Priority
Urgency level of a message:
- `LOW` - Background processing
- `MEDIUM` - Normal processing
- `HIGH` - Prioritized processing
- `CRITICAL` - Immediate attention

### Message Router
Component that directs messages to appropriate agents based on routing rules or capabilities.

### Message Type
Category of A2A message:
- `REQUEST` - Request action
- `RESPONSE` - Reply to request
- `INFORM` - Share information
- `DELEGATE` - Assign task
- `BROADCAST` - Multi-recipient
- `QUERY` - Request information
- `SUBSCRIBE` - Join topic
- `UNSUBSCRIBE` - Leave topic

---

## N

### Namespace
An isolation boundary in shared memory. Agents can only access memories in their namespace.

---

## O

### Observability
The ability to understand system behavior through logging, metrics, and tracing.

### Orphan Agent
A child agent whose parent has terminated. Handling depends on cascade policy.

---

## P

### Payload
The main content/data of a message, typically a dictionary.

### Permission
An authorization to perform a specific action (e.g., `agents:read`, `tools:execute`).

### Procedural Memory
Memory type for storing "how-to" knowledge and learned procedures.

---

## R

### RBAC (Role-Based Access Control)
Authorization model where permissions are assigned to roles, and users/agents are assigned roles.

### Relevance Score
A measure of how well a memory matches a query (0.0 to 1.0).

### Resource Limits
Constraints on agent creation:
- `max_total_agents` - System-wide limit
- `max_agents_per_parent` - Per-parent limit
- `max_family_depth` - Hierarchy depth limit

### Retry Policy
Configuration for automatic retry of failed operations, including delays and maximum attempts.

### Role
A named collection of permissions (e.g., `admin`, `developer`, `viewer`).

---

## S

### Saga Pattern
A workflow execution pattern with compensation. If a step fails, previous steps are rolled back.

### Sandbox
A secure execution environment for running untrusted code with restricted access to system resources.

### Security Context
The security information associated with an agent, including authentication and authorization data.

### Security Level
Classification of message sensitivity:
- `PUBLIC` - No restrictions
- `PRIVATE` - Standard protection
- `SECRET` - Encryption required

### Semantic Memory
Memory type for storing facts, knowledge, and learned information. "What I know."

### Shared Memory
Memory accessible by multiple agents for collaboration and information sharing.

### Spawn Permission
Authorization level for creating child agents:
- `NONE` - Cannot spawn
- `LIMITED` - Restricted spawning
- `UNLIMITED` - No restrictions

### State Graph
A LangGraph construct for managing agent state transitions.

### State Manager
Component that maintains workflow execution state.

---

## T

### Task Result
The outcome of task execution, including success status, result data, and execution metadata.

### Time-Travel Debugging
The ability to replay agent or workflow execution from checkpoints for debugging.

### Tool
A function that an agent can invoke to perform actions. Defined with parameters and permissions.

### Tool Manager
Component that discovers, registers, and executes tools.

### Tracer
Component for distributed tracing using OpenTelemetry. Creates spans for tracking request flow.

### TTL (Time-to-Live)
The duration a message or agent remains valid before expiration.

---

## V

### Vector Store
A database optimized for storing and querying vector embeddings for semantic search.

---

## W

### Workflow
A defined sequence of tasks and transitions executed by the workflow engine.

### Workflow Coordinator
Component that orchestrates multi-agent workflows and manages task distribution.

### Workflow Engine
Component that executes workflows using different patterns (sequential, parallel, saga).

### Working Memory
Short-term memory for active task context. Limited capacity with automatic cleanup.

---

[← Back to Index](INDEX.md)
