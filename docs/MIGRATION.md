# Migration Guide

Step-by-step guides for migrating between versions of the Agentic AI Framework.

---

## Table of Contents

- [Version Compatibility](#version-compatibility)
- [Migrating to 1.0.0](#migrating-to-100)
- [Breaking Changes Summary](#breaking-changes-summary)
- [API Changes](#api-changes)
- [Configuration Changes](#configuration-changes)
- [Data Migration](#data-migration)
- [Testing Your Migration](#testing-your-migration)
- [Rollback Procedures](#rollback-procedures)

---

## Version Compatibility

| From Version | To Version | Difficulty | Breaking Changes |
|--------------|------------|------------|------------------|
| 0.9.x | 1.0.0 | Medium | Yes |
| 0.8.x | 1.0.0 | High | Yes |
| 0.8.x | 0.9.x | Low | Minor |

---

## Migrating to 1.0.0

### Pre-Migration Checklist

- [ ] Backup your configuration files
- [ ] Backup any persistent data (checkpoints, memories)
- [ ] Review the [Breaking Changes Summary](#breaking-changes-summary)
- [ ] Update dependencies in `requirements.txt`
- [ ] Run existing tests to establish baseline

### Step 1: Update Dependencies

```bash
# Update to 1.0.0
pip install agentic-ai-framework==1.0.0

# Or update requirements.txt
# agentic-ai-framework>=1.0.0,<2.0.0
pip install -r requirements.txt
```

### Step 2: Update Memory Module Code

#### MemoryQuery Changes

**Before (0.9.x):**
```python
from agentic.memory.base_memory import MemoryQuery

query = MemoryQuery(
    query_text="search term",
    metadata=None  # Optional, could be None
)
```

**After (1.0.0):**
```python
from agentic.memory.base_memory import MemoryQuery

query = MemoryQuery(
    query_text="search term",
    metadata={}  # Now defaults to empty dict, not None
)

# If you were checking for None, update:
# Before: if query.metadata is not None:
# After:  if query.metadata:
```

**Migration Script:**
```python
# Find and replace in your codebase:
# metadata=None  →  metadata={}
# if query.metadata is not None:  →  if query.metadata:
```

### Step 3: Update Communication Module Code

#### MessageBroker.consume() Changes

**Before (0.9.x):**
```python
messages = await broker.consume(
    agent_id=agent_id,
    max_messages=10,
    timeout_seconds=1.0  # Old parameter name
)
```

**After (1.0.0):**
```python
messages = await broker.consume(
    agent_id=agent_id,
    max_messages=10,
    timeout=1.0  # New parameter name
)
```

**Migration Script:**
```python
# Find and replace:
# timeout_seconds=  →  timeout=
```

#### Empty Payload Handling

**Before (0.9.x):**
```python
# Empty payload {} was rejected for REQUEST messages
message = A2AMessage(
    message_type=MessageType.REQUEST,
    payload={"action": "test"}  # Required non-empty
)
```

**After (1.0.0):**
```python
# Empty payload {} is now allowed for REQUEST messages
message = A2AMessage(
    message_type=MessageType.REQUEST,
    payload={}  # OK - empty dict allowed
)

# Only payload=None is rejected
```

### Step 4: Update Security Module Code

#### Password Hashing Changes

The password hashing algorithm changed from bcrypt to sha256_crypt for compatibility.

**Impact:**
- Existing password hashes remain valid (passlib handles multiple schemes)
- New passwords will use sha256_crypt
- No code changes required

**If you explicitly referenced bcrypt:**
```python
# Before (0.9.x):
from passlib.context import CryptContext
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# After (1.0.0):
from passlib.context import CryptContext
pwd_context = CryptContext(schemes=["sha256_crypt"], deprecated="auto")
```

### Step 5: Update Agent Lifecycle Code

#### Child Agent Registration

**Before (0.9.x):**
```python
# Child agents needed manual registration
children = await parent.spawn_swarm(...)
for child in children:
    await lifecycle_manager.register_agent(child.agent_id, ...)
```

**After (1.0.0):**
```python
# Child agents are automatically registered
children = await parent.spawn_swarm(...)
# No manual registration needed
```

**Migration:** Remove any manual registration code after spawn_swarm calls.

### Step 6: Update Deprecated APIs

#### entry_id → memory_id

**Before (0.9.x):**
```python
entry = MemoryEntry(
    entry_id=uuid4(),  # Deprecated
    ...
)
memory_id = entry.entry_id
```

**After (1.0.0):**
```python
entry = MemoryEntry(
    memory_id=uuid4(),  # Use memory_id
    ...
)
memory_id = entry.memory_id

# Note: entry_id still works as an alias but is deprecated
```

---

## Breaking Changes Summary

### 1.0.0 Breaking Changes

| Component | Change | Impact |
|-----------|--------|--------|
| `MemoryQuery.metadata` | Type changed from `Optional[Dict]` to `Dict` | Update None checks |
| `MessageBroker.consume()` | `timeout_seconds` → `timeout` | Rename parameter |
| Security | bcrypt → sha256_crypt | Transparent (passlib handles) |
| Lifecycle | Auto-registration of child agents | Remove manual registration |
| Memory | `entry_id` deprecated | Use `memory_id` |

---

## API Changes

### New APIs in 1.0.0

```python
# AgentRegistry.get_all_agents()
all_agents = registry.get_all_agents()

# MessageBroker.consume() - improved version
messages = await broker.consume(agent_id, max_messages=None, timeout=0.1)

# MemoryQuery with metadata filtering
query = MemoryQuery(metadata={"namespace": "team-alpha"})
```

### Deprecated APIs

| API | Deprecated In | Replacement | Removal Date |
|-----|---------------|-------------|--------------|
| `MemoryEntry.entry_id` | 1.0.0 | `MemoryEntry.memory_id` | 2.0.0 |
| `MessageBroker.consume(timeout_seconds=)` | 1.0.0 | `timeout=` | 2.0.0 |

---

## Configuration Changes

### Environment Variables

**New in 1.0.0:**
```bash
# Password hashing configuration
AUTH_HASH_SCHEME=sha256_crypt  # Default changed from bcrypt

# Lifecycle manager settings
LIFECYCLE_TTL_CHECK_INTERVAL=5.0
LIFECYCLE_MAX_AGENTS=1000
```

### Settings Updates

**Before (0.9.x):**
```python
# config/settings.py
class Settings:
    password_scheme: str = "bcrypt"
```

**After (1.0.0):**
```python
# config/settings.py
class Settings:
    password_scheme: str = "sha256_crypt"
```

---

## Data Migration

### Memory Data

Memory data format is backward compatible. No migration needed.

### Checkpoint Data

Checkpoint format changed slightly. Run migration:

```python
from agentic.recovery.checkpoint_manager import CheckpointManager

async def migrate_checkpoints():
    """Migrate checkpoints from 0.9.x to 1.0.0 format."""
    manager = CheckpointManager()

    # List all checkpoints
    checkpoints = await manager.list_all()

    for cp in checkpoints:
        # Load old format
        data = await manager.load_raw(cp.id)

        # Update format if needed
        if "version" not in data:
            data["version"] = "1.0.0"
            data["metadata"] = data.get("metadata", {})

            # Save updated format
            await manager.save_raw(cp.id, data)

    print(f"Migrated {len(checkpoints)} checkpoints")
```

### User Data

User data (passwords, sessions) is backward compatible. Existing bcrypt passwords will continue to work.

---

## Testing Your Migration

### Run Test Suite

```bash
# Run all tests
python -m pytest tests/ -v

# Run specific module tests
python -m pytest tests/test_memory_system.py -v
python -m pytest tests/test_communication_system.py -v
python -m pytest tests/test_security_module.py -v
```

### Migration Verification Script

```python
"""
migration_verify.py - Verify 1.0.0 migration
"""
import asyncio
from uuid import uuid4

async def verify_migration():
    errors = []

    # Test 1: MemoryQuery with empty metadata
    try:
        from agentic.memory.base_memory import MemoryQuery
        query = MemoryQuery(query_text="test")
        assert query.metadata == {}
        print("✓ MemoryQuery metadata default works")
    except Exception as e:
        errors.append(f"MemoryQuery: {e}")

    # Test 2: MessageBroker consume
    try:
        from agentic.communication.message_broker import MessageBroker
        broker = MessageBroker()
        await broker.start()
        await broker.register_agent(uuid4())
        # Should accept 'timeout' parameter
        messages = await broker.consume(uuid4(), timeout=0.1)
        await broker.stop()
        print("✓ MessageBroker.consume() works")
    except Exception as e:
        errors.append(f"MessageBroker: {e}")

    # Test 3: Security module
    try:
        from agentic.security.auth_manager import get_auth_manager
        auth = get_auth_manager()
        # Test password hashing
        hash = auth.pwd_context.hash("testpassword")
        assert auth.pwd_context.verify("testpassword", hash)
        print("✓ Password hashing works")
    except Exception as e:
        errors.append(f"Security: {e}")

    # Test 4: Lifecycle manager
    try:
        from agentic.core.lifecycle_manager import get_lifecycle_manager
        manager = get_lifecycle_manager()
        await manager.start()
        await manager.stop()
        print("✓ Lifecycle manager works")
    except Exception as e:
        errors.append(f"Lifecycle: {e}")

    # Summary
    if errors:
        print(f"\n❌ Migration verification failed with {len(errors)} errors:")
        for err in errors:
            print(f"  - {err}")
        return False
    else:
        print("\n✓ All migration checks passed!")
        return True

if __name__ == "__main__":
    asyncio.run(verify_migration())
```

---

## Rollback Procedures

If you need to rollback to a previous version:

### Step 1: Stop Services

```bash
# Stop all running agents and services
pkill -f "python.*agent"
```

### Step 2: Restore Previous Version

```bash
# Rollback to 0.9.x
pip install agentic-ai-framework==0.9.0

# Restore configuration
cp config/settings.py.backup config/settings.py
```

### Step 3: Restore Data

```bash
# Restore from backup
cp -r backup/checkpoints/* data/checkpoints/
cp -r backup/memories/* data/memories/
```

### Step 4: Verify Rollback

```bash
# Run tests
python -m pytest tests/ -v

# Check version
python -c "import src; print(src.__version__)"
```

---

## Getting Help

If you encounter issues during migration:

1. Check the [Troubleshooting Guide](TROUBLESHOOTING.md)
2. Review the [Changelog](CHANGELOG.md) for detailed changes
3. Open an issue on GitHub with:
   - Your current version
   - Target version
   - Error messages
   - Minimal reproduction steps

---

## Future Migrations

### Planned for 2.0.0

- Removal of deprecated `entry_id` field
- Removal of deprecated `timeout_seconds` parameter
- New async-first API design
- Breaking: New memory persistence format

Subscribe to releases to be notified of upcoming changes.

---

[← Back to Index](INDEX.md)
