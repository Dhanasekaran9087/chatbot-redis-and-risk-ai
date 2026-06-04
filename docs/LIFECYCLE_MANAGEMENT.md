# Lifecycle Management

Comprehensive guide to agent lifecycle management in the Agentic AI Framework.

---

## Table of Contents

- [Overview](#overview)
- [Agent States](#agent-states)
- [Lifecycle Manager](#lifecycle-manager)
- [Parent-Child Relationships](#parent-child-relationships)
- [Resource Limits](#resource-limits)
- [TTL and Expiration](#ttl-and-expiration)
- [Cascade Termination](#cascade-termination)
- [Lifecycle Hooks](#lifecycle-hooks)
- [Best Practices](#best-practices)

---

## Overview

The lifecycle management system controls how agents are created, managed, and terminated. It ensures:

- **Resource Control**: Prevents runaway agent creation
- **Relationship Tracking**: Maintains parent-child hierarchies
- **Clean Shutdown**: Proper termination with cascade policies
- **TTL Management**: Automatic cleanup of temporary agents

---

## Agent States

Agents progress through defined states during their lifecycle:

```
CREATED → INITIALIZING → READY → IDLE ↔ RUNNING → TERMINATING → TERMINATED
                           ↓                ↓
                        PAUSED           ERROR
```

### State Definitions

| State | Description | Valid Transitions |
|-------|-------------|-------------------|
| `CREATED` | Agent instance created | → `INITIALIZING` |
| `INITIALIZING` | Setting up resources | → `READY`, `ERROR` |
| `READY` | Prepared to accept work | → `IDLE`, `RUNNING` |
| `IDLE` | Waiting for tasks | → `RUNNING`, `PAUSED`, `TERMINATING` |
| `RUNNING` | Processing a task | → `IDLE`, `ERROR`, `TERMINATING` |
| `PAUSED` | Temporarily suspended | → `IDLE`, `TERMINATING` |
| `TERMINATING` | Shutting down | → `TERMINATED` |
| `TERMINATED` | Fully stopped | (terminal) |
| `ERROR` | In error state | → `IDLE`, `TERMINATING` |

### Checking State

```python
from agentic.core.types import AgentStatus

# Check current state
if agent.state.status == AgentStatus.READY:
    await agent.process_task(task)

# Check if agent can accept work
if agent.state.status in [AgentStatus.READY, AgentStatus.IDLE]:
    # Agent is available
    pass
```

---

## Lifecycle Manager

The `AgentLifecycleManager` is the central component for lifecycle operations.

### Initialization

```python
from agentic.core.lifecycle_manager import (
    AgentLifecycleManager,
    ResourceLimits,
    get_lifecycle_manager
)

# Create with custom limits
limits = ResourceLimits(
    max_total_agents=1000,
    max_agents_per_parent=50,
    max_family_depth=5,
    max_spawn_rate_per_minute=100,
    default_ttl_seconds=3600
)

manager = AgentLifecycleManager(limits=limits)
await manager.start()

# Or use the global singleton
manager = get_lifecycle_manager()
```

### Registering Agents

```python
from agentic.core.lifecycle_manager import SpawnPermission

# Register a new agent
await manager.register_agent(
    agent_id=agent.agent_id,
    agent_type="worker",
    parent_id=parent_agent.agent_id,  # Optional
    spawn_permission=SpawnPermission.LIMITED,
    ttl_seconds=3600  # 1 hour
)
```

### Unregistering Agents

```python
# Unregister with cascade (terminates children)
await manager.unregister_agent(
    agent_id=agent.agent_id,
    cascade=True
)

# Unregister without cascade (orphans children)
await manager.unregister_agent(
    agent_id=agent.agent_id,
    cascade=False
)
```

---

## Parent-Child Relationships

### Creating Hierarchies

Agents can spawn child agents to form hierarchies:

```python
# Parent agent spawns children
children = await parent_agent.spawn_swarm(
    agent_type="worker",
    count=3,
    capabilities=["processing"],
    name_prefix="worker",
    ttl_seconds=1800  # 30 minutes
)

# Children are automatically registered with the lifecycle manager
for child in children:
    print(f"Child: {child.agent_id}, Parent: {parent_agent.agent_id}")
```

### Querying Relationships

```python
# Get direct children
children = manager.get_children(parent_id)

# Get full family tree
tree = manager.get_family_tree(parent_id)
# Returns: {"agent_id": ..., "children": [...]}

# Get parent of an agent
parent = manager.get_parent(child_id)

# Get all descendants
descendants = manager.get_descendants(parent_id)
```

### Depth Limits

Hierarchies have a maximum depth to prevent unbounded nesting:

```python
limits = ResourceLimits(
    max_family_depth=5  # Maximum 5 levels deep
)

# Attempting to spawn beyond depth limit raises error
can_spawn, reason = await manager.can_spawn(deep_agent_id)
if not can_spawn:
    print(f"Cannot spawn: {reason}")
    # "Maximum family depth (5) reached"
```

---

## Resource Limits

### Configuring Limits

```python
limits = ResourceLimits(
    # Total agents in the system
    max_total_agents=1000,

    # Children per parent
    max_agents_per_parent=50,

    # Hierarchy depth
    max_family_depth=5,

    # Rate limiting: spawns per minute per agent
    max_spawn_rate_per_minute=100,

    # Default TTL for new agents
    default_ttl_seconds=None  # None = no expiration
)
```

### Checking Limits

```python
# Check if spawning is allowed
can_spawn, reason = await manager.can_spawn(parent_id)

if not can_spawn:
    if "total agents" in reason:
        # System at capacity
        pass
    elif "per parent" in reason:
        # Parent has too many children
        pass
    elif "depth" in reason:
        # Hierarchy too deep
        pass
    elif "rate" in reason:
        # Spawning too fast
        pass
```

### Resource Monitoring

```python
# Get current resource usage
stats = manager.get_statistics()
print(f"Total agents: {stats['total_agents']}")
print(f"Active agents: {stats['active_agents']}")
print(f"Agents by type: {stats['by_type']}")
```

---

## TTL and Expiration

### Setting TTL

```python
# Set TTL at registration
await manager.register_agent(
    agent_id=agent_id,
    agent_type="temporary",
    ttl_seconds=300  # 5 minutes
)

# Or at spawn time
children = await parent.spawn_swarm(
    agent_type="worker",
    count=5,
    ttl_seconds=600  # 10 minutes
)
```

### TTL Monitoring

The lifecycle manager automatically monitors TTL:

```python
# Manager checks TTL periodically
manager = AgentLifecycleManager(
    ttl_check_interval=5.0  # Check every 5 seconds
)

# Expired agents are automatically terminated
```

### Extending TTL

```python
# Extend an agent's TTL
await manager.extend_ttl(
    agent_id=agent_id,
    additional_seconds=600  # Add 10 more minutes
)

# Or set absolute expiration
await manager.set_expiration(
    agent_id=agent_id,
    expires_at=datetime.utcnow() + timedelta(hours=1)
)
```

---

## Cascade Termination

### Cascade Policies

When a parent terminates, cascade policy determines child handling:

```python
from agentic.core.lifecycle_manager import CascadePolicy

# CASCADE_ALL: Terminate all children recursively
await manager.register_agent(
    agent_id=parent_id,
    cascade_policy=CascadePolicy.CASCADE_ALL
)

# CASCADE_NONE: Leave children running (they become orphans)
await manager.register_agent(
    agent_id=parent_id,
    cascade_policy=CascadePolicy.CASCADE_NONE
)

# ORPHAN_ADOPT: Reassign children to grandparent
await manager.register_agent(
    agent_id=parent_id,
    cascade_policy=CascadePolicy.ORPHAN_ADOPT
)
```

### Orphan Handling

```python
# Get all orphaned agents
orphans = manager.get_orphans()

# Adopt orphan to new parent
await manager.adopt_orphan(
    orphan_id=orphan_id,
    new_parent_id=new_parent_id
)

# Terminate all orphans
await manager.terminate_orphans()
```

---

## Lifecycle Hooks

Hooks allow custom code execution at lifecycle events:

### Available Hooks

| Hook | Trigger | Use Case |
|------|---------|----------|
| `on_create` | Agent instantiated | Resource allocation |
| `on_initialize` | After initialization | Connection setup |
| `on_message` | Message received | Logging, validation |
| `on_task_start` | Task begins | Metrics, state save |
| `on_task_complete` | Task ends | Cleanup, reporting |
| `on_error` | Error occurs | Error handling |
| `on_terminate` | Before termination | Resource cleanup |

### Registering Hooks

```python
# Register a hook function
async def log_message(agent, message):
    print(f"Agent {agent.agent_id} received: {message}")

agent.register_hook("on_message", log_message)

# Register multiple hooks
agent.register_hook("on_error", error_handler)
agent.register_hook("on_error", alert_handler)  # Both will be called

# Unregister a hook
agent.unregister_hook("on_message", log_message)
```

### Hook Execution Order

Hooks are executed in registration order:

```python
agent.register_hook("on_task_start", first_handler)
agent.register_hook("on_task_start", second_handler)
# first_handler runs, then second_handler
```

---

## Best Practices

### 1. Always Set Resource Limits

```python
# Don't use unlimited resources in production
limits = ResourceLimits(
    max_total_agents=1000,
    max_agents_per_parent=20,
    max_family_depth=3
)
```

### 2. Use TTL for Temporary Agents

```python
# Temporary workers should expire
workers = await parent.spawn_swarm(
    agent_type="temp_worker",
    count=10,
    ttl_seconds=300  # Expire after 5 minutes
)
```

### 3. Clean Up with Cascade

```python
# Use CASCADE_ALL for work groups
await manager.register_agent(
    agent_id=coordinator_id,
    cascade_policy=CascadePolicy.CASCADE_ALL
)
# When coordinator terminates, all workers terminate
```

### 4. Monitor Lifecycle Events

```python
# Add observability hooks
async def track_lifecycle(agent, event):
    metrics.increment(f"agent.lifecycle.{event}")

agent.register_hook("on_initialize", lambda a: track_lifecycle(a, "init"))
agent.register_hook("on_terminate", lambda a: track_lifecycle(a, "term"))
```

### 5. Handle Errors Gracefully

```python
async def error_handler(agent, error):
    logger.error(f"Agent {agent.agent_id} error: {error}")

    # Attempt recovery
    if recoverable(error):
        await agent.recover()
    else:
        await agent.terminate()

agent.register_hook("on_error", error_handler)
```

### 6. Use Spawn Permission Appropriately

```python
# Top-level coordinators: unlimited
await manager.register_agent(
    agent_id=coordinator_id,
    spawn_permission=SpawnPermission.UNLIMITED
)

# Workers: limited spawning
await manager.register_agent(
    agent_id=worker_id,
    spawn_permission=SpawnPermission.LIMITED
)

# Leaf agents: no spawning
await manager.register_agent(
    agent_id=leaf_id,
    spawn_permission=SpawnPermission.NONE
)
```

---

## Troubleshooting

### Agent Won't Spawn

```python
can_spawn, reason = await manager.can_spawn(parent_id)
print(f"Can spawn: {can_spawn}, Reason: {reason}")
```

Common reasons:
- Resource limits reached
- Parent doesn't have spawn permission
- Maximum depth exceeded
- Rate limit exceeded

### Orphaned Agents

```python
# Find and handle orphans
orphans = manager.get_orphans()
for orphan_id in orphans:
    info = manager.get_agent_info(orphan_id)
    print(f"Orphan: {orphan_id}, Created: {info.created_at}")
```

### Memory Leaks

Ensure terminated agents are properly unregistered:

```python
# Always unregister on termination
async def cleanup_hook(agent):
    await manager.unregister_agent(agent.agent_id)

agent.register_hook("on_terminate", cleanup_hook)
```

---

[← Back to Index](INDEX.md)
