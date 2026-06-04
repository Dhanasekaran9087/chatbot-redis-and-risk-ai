# 🔧 Troubleshooting Guide

Common issues and solutions for the Agentic AI Framework.

## 🐛 Test Issues

### Tests Hang Indefinitely

**Symptoms:**
- `pytest` hangs and never completes
- Tests timeout after 30+ seconds
- Ctrl+C required to stop tests

**Causes:**
- Async tasks not properly cleaned up
- Message broker background tasks blocking shutdown
- Event loop not closing

**Solutions:**

```bash
# Run tests with explicit timeout
pytest -v --timeout=30

# Check for hanging async tasks
pytest -v --tb=short

# Clear pytest cache
pytest --cache-clear
```

For Python 3.12+, ensure proper async cleanup in fixtures:

```python
@pytest.fixture
async def my_fixture():
    resource = await create_resource()
    yield resource
    # Force cleanup with timeout
    try:
        await asyncio.wait_for(resource.cleanup(), timeout=2.0)
    except asyncio.TimeoutError:
        # Force shutdown
        resource._shutdown = True
```

### RuntimeWarning: coroutine was never awaited

**Cause:** Async function called without `await`.

**Solution:**
```python
# ❌ Wrong
result = my_async_function()

# ✅ Correct
result = await my_async_function()
```

### Event Loop Already Running

**Cause:** Trying to run asyncio.run() when loop already exists.

**Solution:**
```python
# In Jupyter/IPython
await my_async_function()

# In regular Python
asyncio.run(my_async_function())
```

## 🔌 Import and Module Issues

### ModuleNotFoundError

**Symptoms:**
```
ModuleNotFoundError: No module named 'src'
```

**Solutions:**

```bash
# Ensure you're in project root
cd /path/to/agentic_ai_framework

# Add to PYTHONPATH
export PYTHONPATH="${PYTHONPATH}:$(pwd)"

# Or install in development mode
pip install -e .
```

### ImportError in Sandbox

**Symptoms:**
```
ImportError: __import__ not found
```

**Cause:** Sandbox restricts imports for security.

**Solution:**
```python
from agentic.tools.sandbox import Sandbox, SandboxConfig

# Allow specific imports
config = SandboxConfig(
    allowed_imports={"math", "json", "datetime"}
)
sandbox = Sandbox(config)
```

## 🔄 Communication Issues

### Message Not Delivered

**Symptoms:**
- Agent sends message but recipient never receives it
- No errors raised

**Debugging:**

```python
# Enable debug logging
import logging
logging.basicConfig(level=logging.DEBUG)

# Check agent registration
message_bus = MessageBus()
is_registered = message_bus.is_agent_registered(recipient_id)
print(f"Recipient registered: {is_registered}")

# Check message status
broker = MessageBroker()
status = broker.get_message_status(message.id)
print(f"Message status: {status}")
```

### AttributeError: 'A2AMessage' object has no attribute 'priority'

**Cause:** Priority is in metadata, not on message directly.

**Solution:**
```python
# ❌ Wrong
message.priority

# ✅ Correct
message.metadata.priority
```

### Broadcast Messages Not Received

**Cause:** Topic mismatch or no subscribers.

**Solution:**
```python
# Ensure topic in metadata
message = A2AMessage(
    sender=AgentIdentifier(id=sender_id, type="sender"),
    recipient=AgentIdentifier(id=uuid4(), type="broadcast"),
    message_type=MessageType.BROADCAST,
    payload={"data": "value"},
    metadata={"topic": "my_topic"}  # ← Add topic here
)

# Subscribe before sending
await message_bus.subscribe(agent_id, "my_topic")
```

## 💾 Memory System Issues

### Metadata Filtering Returns No Results

**Cause:** Metadata not properly stored or query mismatch.

**Solution:**
```python
# Ensure metadata is stored
await memory.store(
    content="Python programming",
    metadata={"language": "python", "category": "programming"}
)

# Query with exact match
query = MemoryQuery(
    memory_type=MemoryType.SEMANTIC,
    metadata={"language": "python"}  # Must match exactly
)
results = await memory.retrieve(query)
```

### Memory Search Returns Empty

**Causes:**
1. Relevance threshold too high
2. Memory not indexed
3. Agent ID mismatch

**Solutions:**
```python
# Lower relevance threshold
query = MemoryQuery(
    query_text="search term",
    min_relevance=0.0,  # Default is often 0.5
    max_results=50
)

# Check without agent filter
query = MemoryQuery(
    query_text="search term",
    agent_id=None  # Search all agents
)
```

## 🏗️ Agent Lifecycle Issues

### "Agent not found" During Spawn

**Symptoms:**
```
Exception: Cannot spawn swarm: Agent xxx-xxx not found
```

**Cause:** Agent not registered with lifecycle manager.

**Solution:**
```python
# Always register after creating
agent = await factory.create_from_specification(spec)

await lifecycle_manager.register_agent(
    agent_id=agent.agent_id,
    agent_type="worker",
    spawn_permission=SpawnPermission.UNLIMITED
)

# Now agent can spawn children
children = await agent.spawn_swarm(agent_type="worker", count=2)
```

### Agent Spawn Permission Denied

**Cause:** Spawn permission not granted or limits exceeded.

**Solution:**
```python
# Check permission
allowed, reason = await lifecycle_manager.check_spawn_permission(
    parent_id=agent.agent_id,
    count=2
)
if not allowed:
    print(f"Cannot spawn: {reason}")

# Grant unlimited permission
await lifecycle_manager.register_agent(
    agent_id=agent.agent_id,
    agent_type="coordinator",
    spawn_permission=SpawnPermission.UNLIMITED
)
```

## 🔐 Security & Sandbox Issues

### Sandbox Blocks Required Code

**Symptoms:**
- Safe code raises `ValidationError`
- Legitimate operations blocked

**Solution:**
```python
# Customize sandbox config
config = SandboxConfig(
    allowed_imports={"math", "json", "datetime", "collections"},
    allowed_builtins={"print", "len", "range"},  # Add needed builtins
    max_execution_time=10.0,  # Increase timeout if needed
)
```

### Code Validation False Positives

**Cause:** Overly restrictive validation.

**Workaround:**
```python
# Disable specific checks (use carefully!)
code_validator.disable_check("eval")  # Not recommended
```

## 🌐 LLM Integration Issues

### API Rate Limiting

**Symptoms:**
```
RateLimitError: You exceeded your current quota
```

**Solutions:**
```python
# Add retry with backoff
from tenacity import retry, wait_exponential

@retry(wait=wait_exponential(multiplier=1, min=4, max=60))
async def call_llm(prompt):
    return await llm.complete(prompt)
```

### Timeout Errors

**Solution:**
```python
# Increase timeout
config = {
    "request_timeout": 120.0,  # seconds
    "max_retries": 3
}
```

## 📊 Performance Issues

### Slow Test Execution

**Causes:**
1. Too many agents created
2. Insufficient cleanup
3. Memory accumulation

**Solutions:**
```bash
# Run tests in parallel
pytest -n auto

# Skip slow tests during development
pytest -m "not slow"

# Profile tests
pytest --durations=10
```

### High Memory Usage

**Solution:**
```python
# Clear memory periodically
await memory_manager.consolidate(agent_id)

# Limit memory retention
working_memory = WorkingMemory(capacity=50)  # Smaller capacity

# Use TTL for agents
spec = AgentSpecification(
    agent_type="worker",
    ttl_seconds=3600  # Auto-cleanup after 1 hour
)
```

## 🐍 Python Version Issues

### Python 3.12 Compatibility

**Issue:** Tests hang or fail with Python 3.12.

**Cause:** Stricter async cleanup requirements.

**Solution:** Already fixed in latest code. Ensure you have:
- Message broker aggressive shutdown (0.1s timeout)
- Proper `await asyncio.sleep(0)` in async dequeue methods
- Fixture-level cleanup timeouts

### Python 3.11 vs 3.12 Differences

Use Python 3.11 or 3.12. Python 3.10 and below not supported.

## 🔍 Debugging Tips

### Enable Debug Logging

```python
import logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
```

### Use Async Debugging

```python
# Set event loop debug mode
import asyncio
asyncio.get_event_loop().set_debug(True)

# Or via environment
export PYTHONASYNCIODEBUG=1
```

### Inspect Agent State

```python
# Get agent health
health = await agent.get_health()
print(f"Health: {health}")

# Get snapshot
snapshot = await agent.create_snapshot()
print(f"State: {snapshot}")

# Check lifecycle
info = lifecycle_manager.get_agent_info(agent.agent_id)
print(f"Info: {info}")
```

## 🆘 Getting More Help

If your issue isn't listed here:

1. **Check Logs:** Set `LOG_LEVEL=DEBUG` and review output
2. **Search Issues:** [GitHub Issues](https://github.com/yourusername/agentic_ai_framework/issues)
3. **Ask Community:** [GitHub Discussions](https://github.com/yourusername/agentic_ai_framework/discussions)
4. **File Bug:** Include minimal reproduction case

### Bug Report Template

```markdown
**Environment:**
- Python version: 3.12.3
- OS: Ubuntu 22.04
- Framework version: main branch, commit abc123

**Issue:**
Brief description

**Reproduction:**
```python
# Minimal code to reproduce
```

**Expected:** What should happen
**Actual:** What actually happens
**Logs:** Relevant log output
```

---

**Still stuck?** Return to [INDEX](INDEX.md) or check [TESTING](TESTING.md) for test-specific issues.
