# Test Suite

Comprehensive test suite for the Agentic AI Framework.

## Test Coverage

**118 passing tests, 1 skipped** ✅

## Running Tests

```bash
# Run all tests
pytest

# Run with verbose output
pytest -v

# Run specific test file
pytest tests/test_communication_system.py -v

# Run tests matching pattern
pytest -k "test_agent" -v

# Run with coverage
pytest --cov=src tests/

# Parallel execution
pytest -n auto
```

## Test Organization

```
tests/
├── e2e/                          # End-to-end scenarios
│   └── test_production_scenarios.py
├── integration/                  # Integration tests
│   └── test_multi_agent_system.py
├── test_agent_components.py      # Agent lifecycle tests
├── test_communication_system.py  # Communication layer tests
├── test_lifecycle_manager.py     # Lifecycle management tests
├── test_memory_system.py         # Memory system tests
└── test_tool_system.py           # Tool and sandbox tests
```

## Test Categories

### Unit Tests
- Fast, isolated component tests
- Mock external dependencies
- Run frequently during development

### Integration Tests
- Test component interactions
- Use real implementations
- Verify end-to-end flows

### E2E Tests
- Production-like scenarios
- Multiple agents collaborating
- Performance validation

## Fixtures

Common fixtures available:

- `lifecycle_manager` - LifecycleManager instance
- `agent_factory` - AgentFactory instance
- `message_bus` - MessageBus instance
- `message_broker` - MessageBroker instance
- `shared_memory` - SharedMemory instance

## Test Guidelines

1. **Use async/await** for all async tests
2. **Clean up resources** in fixture teardown
3. **Mark slow tests** with `@pytest.mark.slow`
4. **Use descriptive names** - `test_<what>_<condition>_<expected>`
5. **Keep tests isolated** - No shared state between tests

## Debugging Tests

```bash
# Show print statements
pytest -s

# Stop on first failure
pytest -x

# Show full traceback
pytest --tb=long

# Debug mode
pytest --pdb

# Async debug mode
PYTHONASYNCIODEBUG=1 pytest -v
```

## Known Issues

### Skipped Tests

- `test_sandbox_timeout`: Requires process-level isolation for timeout support

### Python 3.12 Compatibility

All tests now pass on Python 3.12 with improved async cleanup.

## Contributing Tests

When adding new features:

1. Add unit tests for components
2. Add integration tests for interactions
3. Update this README if adding new categories
4. Ensure all tests pass: `pytest -v`

## CI/CD

Tests run automatically on:
- Every push
- Pull requests
- Release builds

Target: 100% pass rate, >90% coverage

---

For more testing information, see [TESTING.md](../docs/TESTING.md).
