# 🧪 Testing Guide

Comprehensive guide to testing the Agentic AI Framework.

---

## 📋 Table of Contents

- [Overview](#overview)
- [Quick Start](#quick-start)
- [Test Organization](#test-organization)
- [Running Tests](#running-tests)
- [Writing Tests](#writing-tests)
- [Test Coverage](#test-coverage)
- [Best Practices](#best-practices)
- [CI/CD Integration](#cicd-integration)
- [Troubleshooting](#troubleshooting)

---

## 🎯 Overview

The framework includes a comprehensive test suite with:

- **2,700+ lines** of test code
- **150+ test cases** covering critical functionality
- **~70% code coverage** across major components
- **Unit, Integration, and E2E tests**
- **Async/await support** throughout
- **Pytest framework** with best practices

### Test Types

| Type | Purpose | Count | Coverage |
|------|---------|-------|----------|
| **Unit Tests** | Test individual components | 120+ | Core functionality |
| **Integration Tests** | Test component interactions | 8+ | Multi-component flows |
| **E2E Tests** | Test complete workflows | 6+ | Production scenarios |

---

## 🚀 Quick Start

### Prerequisites

```bash
# Install test dependencies
pip install pytest pytest-asyncio pytest-cov pytest-xdist

# Or install all dev dependencies
pip install -r requirements-dev.txt
```

### Run All Tests

```bash
# Simple run
pytest

# With verbose output
pytest -v

# With coverage
pytest --cov=src --cov-report=html
```

### Run Specific Tests

```bash
# Specific file
pytest tests/test_memory_system.py

# Specific test function
pytest tests/test_memory_system.py::test_episodic_memory_store

# By marker
pytest -m unit          # Unit tests only
pytest -m integration   # Integration tests
pytest -m e2e           # End-to-end tests
```

---

## 📁 Test Organization

### Directory Structure

```
tests/
├── __init__.py                          # Test package init
├── pytest.ini                           # Pytest configuration
│
├── test_memory_system.py               # Memory component tests
├── test_communication_system.py        # Communication tests
├── test_tool_system.py                 # Tool system tests
├── test_agent_components.py            # Agent tests
├── test_lifecycle_manager.py           # Lifecycle tests
│
├── integration/                         # Integration tests
│   ├── __init__.py
│   └── test_multi_agent_system.py      # Multi-agent scenarios
│
├── e2e/                                 # End-to-end tests
│   ├── __init__.py
│   └── test_production_scenarios.py    # Production workflows
│
└── unit/                                # Additional unit tests
    └── __init__.py
```

### Test File Naming

- **Unit tests**: `test_<component>.py`
- **Integration tests**: `test_<feature>_integration.py`
- **E2E tests**: `test_<scenario>_e2e.py`

### Test Function Naming

```python
# Good names (descriptive and clear)
def test_episodic_memory_stores_entry()
def test_tool_execution_with_valid_parameters()
def test_agent_spawning_respects_resource_limits()

# Bad names (vague)
def test_memory()
def test_tool()
def test_agent()
```

---

## 🏃 Running Tests

### Basic Commands

```bash
# Run all tests
pytest

# Stop on first failure
pytest -x

# Run last failed tests
pytest --lf

# Run tests in parallel (requires pytest-xdist)
pytest -n auto

# Run with detailed output
pytest -vv
```

### Filtering Tests

#### By Test File

```bash
# Single file
pytest tests/test_memory_system.py

# Multiple files
pytest tests/test_memory_system.py tests/test_communication_system.py

# Pattern matching
pytest tests/test_agent*.py
```

#### By Test Name

```bash
# Specific test
pytest tests/test_memory_system.py::test_episodic_memory_store

# Tests matching pattern
pytest -k "memory and store"
pytest -k "not slow"
```

#### By Marker

```bash
# Run unit tests only
pytest -m unit

# Run integration tests
pytest -m integration

# Run E2E tests
pytest -m e2e

# Run fast tests only
pytest -m "not slow"

# Combine markers
pytest -m "unit and not slow"
```

### Coverage Reports

```bash
# Generate HTML coverage report
pytest --cov=src --cov-report=html

# Terminal coverage report
pytest --cov=src --cov-report=term

# Generate XML report (for CI)
pytest --cov=src --cov-report=xml

# Show missing lines
pytest --cov=src --cov-report=term-missing
```

View HTML report:
```bash
# Open in browser
open htmlcov/index.html  # macOS
xdg-open htmlcov/index.html  # Linux
start htmlcov/index.html  # Windows
```

### Performance Testing

```bash
# Show slowest tests
pytest --durations=10

# Show all test durations
pytest --durations=0

# Benchmark specific tests
pytest tests/test_memory_system.py --durations=0
```

---

## ✍️ Writing Tests

### Basic Test Structure

```python
"""
Tests for <component name>.

Tests:
- Feature 1
- Feature 2
- Edge cases
"""

import pytest
from uuid import uuid4

from agentic.module.component import Component


@pytest.fixture
async def component():
    """Fixture for component setup."""
    comp = Component()
    await comp.initialize()
    
    yield comp
    
    # Cleanup
    await comp.cleanup()


@pytest.mark.asyncio
async def test_component_basic_operation(component):
    """Test basic operation of component."""
    # Arrange
    input_data = {"key": "value"}
    
    # Act
    result = await component.process(input_data)
    
    # Assert
    assert result is not None
    assert result["status"] == "success"


@pytest.mark.asyncio
async def test_component_error_handling(component):
    """Test error handling."""
    # Should raise ValueError for invalid input
    with pytest.raises(ValueError):
        await component.process(None)
```

### Async Test Example

```python
@pytest.mark.asyncio
async def test_async_operation():
    """Test async operation."""
    manager = AsyncManager()
    await manager.start()
    
    try:
        result = await manager.process()
        assert result is not None
    finally:
        await manager.stop()
```

### Fixture Examples

#### Simple Fixture

```python
@pytest.fixture
def simple_config():
    """Provide test configuration."""
    return {"setting": "value"}
```

#### Async Fixture

```python
@pytest.fixture
async def async_component():
    """Async fixture with setup/teardown."""
    component = Component()
    await component.initialize()
    
    yield component
    
    await component.cleanup()
```

#### Parameterized Fixture

```python
@pytest.fixture(params=[1, 2, 3])
def numbers(request):
    """Provide different numbers."""
    return request.param


def test_with_numbers(numbers):
    """Test runs 3 times with different numbers."""
    assert numbers > 0
```

### Parameterized Tests

```python
@pytest.mark.parametrize("input,expected", [
    ("hello", "HELLO"),
    ("world", "WORLD"),
    ("test", "TEST"),
])
def test_uppercase(input, expected):
    """Test uppercase conversion."""
    assert input.upper() == expected


@pytest.mark.parametrize("value,valid", [
    (10, True),
    (-5, False),
    (0, True),
    (100, True),
])
def test_validation(value, valid):
    """Test validation logic."""
    result = validate(value)
    assert result == valid
```

### Testing Exceptions

```python
def test_raises_value_error():
    """Test that ValueError is raised."""
    with pytest.raises(ValueError):
        process_data(None)


def test_raises_with_message():
    """Test exception message."""
    with pytest.raises(ValueError, match="Invalid input"):
        process_data(None)


@pytest.mark.asyncio
async def test_async_exception():
    """Test async exception."""
    with pytest.raises(RuntimeError):
        await async_operation()
```

### Mocking Examples

```python
from unittest.mock import Mock, AsyncMock, patch


def test_with_mock():
    """Test with mock object."""
    mock_service = Mock()
    mock_service.get_data.return_value = {"key": "value"}
    
    result = process_with_service(mock_service)
    
    assert result is not None
    mock_service.get_data.assert_called_once()


@pytest.mark.asyncio
async def test_with_async_mock():
    """Test with async mock."""
    mock_service = AsyncMock()
    mock_service.fetch.return_value = "data"
    
    result = await process_async(mock_service)
    
    assert result == "data"
    mock_service.fetch.assert_awaited_once()


@patch('src.module.external_service')
def test_with_patch(mock_service):
    """Test with patched dependency."""
    mock_service.return_value.get.return_value = "mocked"
    
    result = function_using_service()
    
    assert result == "mocked"
```

---

## 📊 Test Coverage

### Current Coverage

```
Component                Coverage
─────────────────────   ────────
Memory System            ✅ 85%
Communication System     ✅ 80%
Tool System              ✅ 85%
Agent Components         ✅ 75%
Lifecycle Manager        ✅ 90%
Integration Scenarios    ✅ 70%
E2E Workflows           ✅ 65%
─────────────────────   ────────
Overall                  ✅ 70%
```

### Generating Coverage Reports

```bash
# HTML report (most detailed)
pytest --cov=src --cov-report=html

# Terminal report
pytest --cov=src

# With missing lines
pytest --cov=src --cov-report=term-missing

# Multiple formats
pytest --cov=src --cov-report=html --cov-report=xml --cov-report=term
```

### Coverage Configuration

In `pytest.ini`:

```ini
[coverage:run]
source = src
omit =
    */tests/*
    */test_*.py
    */__pycache__/*

[coverage:report]
precision = 2
skip_empty = True
show_missing = True
```

### Improving Coverage

1. **Identify gaps**: `pytest --cov=src --cov-report=term-missing`
2. **Write tests**: Focus on uncovered lines
3. **Verify**: Re-run coverage to confirm improvement

---

## 💡 Best Practices

### DO ✅

#### Write Clear Test Names

```python
# Good
def test_agent_spawns_children_within_resource_limits():
    pass

# Bad
def test_agent():
    pass
```

#### Use Fixtures for Setup

```python
@pytest.fixture
async def initialized_manager():
    """Provide initialized manager."""
    manager = Manager()
    await manager.initialize()
    yield manager
    await manager.cleanup()


async def test_with_fixture(initialized_manager):
    """Use fixture instead of manual setup."""
    result = await initialized_manager.process()
    assert result is not None
```

#### Test One Thing Per Test

```python
# Good
def test_addition():
    assert add(2, 2) == 4


def test_subtraction():
    assert subtract(5, 3) == 2


# Bad
def test_math():
    assert add(2, 2) == 4
    assert subtract(5, 3) == 2
    assert multiply(3, 3) == 9
```

#### Use AAA Pattern (Arrange-Act-Assert)

```python
def test_process_data():
    # Arrange
    data = {"input": "test"}
    processor = DataProcessor()
    
    # Act
    result = processor.process(data)
    
    # Assert
    assert result["output"] == "processed_test"
```

#### Test Edge Cases

```python
def test_boundary_conditions():
    """Test edge cases."""
    assert validate(0) is True      # Boundary
    assert validate(-1) is False    # Below boundary
    assert validate(1) is True      # Above boundary


def test_empty_input():
    """Test with empty input."""
    assert process([]) == []


def test_null_input():
    """Test with null input."""
    with pytest.raises(ValueError):
        process(None)
```

### DON'T ❌

#### Don't Test Implementation Details

```python
# Bad - testing internal method
def test_internal_method():
    obj = MyClass()
    assert obj._internal_method() == "value"


# Good - testing public API
def test_public_behavior():
    obj = MyClass()
    result = obj.public_method()
    assert result == "expected"
```

#### Don't Have Complex Logic in Tests

```python
# Bad
def test_with_logic():
    values = []
    for i in range(10):
        if i % 2 == 0:
            values.append(process(i))
    assert all(v > 0 for v in values)


# Good
def test_simple():
    result = process(2)
    assert result > 0
```

#### Don't Ignore Flaky Tests

```python
# Bad
@pytest.mark.skip("Test is flaky")
def test_something():
    pass


# Good - fix the underlying issue
def test_something():
    # Use proper waits/retries
    # Fix race conditions
    # Make test deterministic
    pass
```

---

## 🔄 CI/CD Integration

### GitHub Actions Example

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    strategy:
      matrix:
        python-version: [3.10, 3.11]
    
    steps:
    - uses: actions/checkout@v2
    
    - name: Set up Python ${{ matrix.python-version }}
      uses: actions/setup-python@v2
      with:
        python-version: ${{ matrix.python-version }}
    
    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install -r requirements-dev.txt
    
    - name: Run tests
      run: |
        pytest --cov=src --cov-report=xml
    
    - name: Upload coverage
      uses: codecov/codecov-action@v2
      with:
        file: ./coverage.xml
```

### GitLab CI Example

```yaml
test:
  image: python:3.10
  
  before_script:
    - pip install -r requirements.txt
    - pip install -r requirements-dev.txt
  
  script:
    - pytest --cov=src --cov-report=term --cov-report=xml
  
  coverage: '/TOTAL.*\s+(\d+%)$/'
  
  artifacts:
    reports:
      coverage_report:
        coverage_format: cobertura
        path: coverage.xml
```

### Pre-commit Hook

```bash
# .git/hooks/pre-commit
#!/bin/bash

echo "Running tests..."
pytest -x

if [ $? -ne 0 ]; then
    echo "Tests failed. Commit aborted."
    exit 1
fi

echo "All tests passed!"
```

---

## 🐛 Troubleshooting

### Common Issues

#### Import Errors

```bash
# Problem
ImportError: No module named 'src'

# Solution
# Add to pytest.ini or conftest.py
import sys
sys.path.insert(0, os.path.abspath('.'))
```

#### Async Test Not Running

```python
# Problem
RuntimeWarning: coroutine 'test_async' was never awaited

# Solution
# Add @pytest.mark.asyncio decorator
@pytest.mark.asyncio
async def test_async():
    await some_async_function()
```

#### Fixture Not Found

```bash
# Problem
fixture 'my_fixture' not found

# Solution
# Ensure fixture is in conftest.py or same file
# conftest.py
@pytest.fixture
def my_fixture():
    return "value"
```

#### Tests Hanging

```bash
# Problem
Tests hang indefinitely

# Solution
# Add timeout to pytest.ini
[pytest]
timeout = 300

# Or use pytest-timeout
pip install pytest-timeout
pytest --timeout=60
```

### Debug Tests

```bash
# Print output
pytest -s

# Drop into debugger on failure
pytest --pdb

# Drop into debugger immediately
pytest --pdb --pdbcls=IPython.terminal.debugger:Pdb

# Show local variables on failure
pytest -l

# Verbose output
pytest -vv
```

### Performance Issues

```bash
# Find slow tests
pytest --durations=10

# Run tests in parallel
pytest -n auto

# Profile tests
pip install pytest-profiling
pytest --profile
```

---

## 📚 Additional Resources

### Pytest Documentation
- [Official Pytest Docs](https://docs.pytest.org/)
- [Pytest Async Docs](https://pytest-asyncio.readthedocs.io/)
- [Pytest Coverage](https://pytest-cov.readthedocs.io/)

### Framework-Specific Docs
- [Test Suite README](../tests/README.md)
- [Writing Agent Tests](AGENT_DEVELOPMENT.md#testing)
- [Integration Test Guide](../tests/integration/README.md)

### Best Practices
- [Python Testing Best Practices](https://docs.python-guide.org/writing/tests/)
- [Test-Driven Development](https://en.wikipedia.org/wiki/Test-driven_development)

---

## 🎯 Quick Reference

### Most Common Commands

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src

# Run specific file
pytest tests/test_memory_system.py

# Run by marker
pytest -m unit

# Stop on first failure
pytest -x

# Verbose output
pytest -v

# Show print statements
pytest -s

# Debug on failure
pytest --pdb
```

### Test Markers

| Marker | Usage | Example |
|--------|-------|---------|
| `unit` | Unit tests | `@pytest.mark.unit` |
| `integration` | Integration tests | `@pytest.mark.integration` |
| `e2e` | End-to-end tests | `@pytest.mark.e2e` |
| `slow` | Slow tests | `@pytest.mark.slow` |
| `asyncio` | Async tests | `@pytest.mark.asyncio` |

---

<p align="center">
  <b>Happy Testing! 🧪</b>
</p>

<p align="center">
  <sub>Questions? Check the <a href="../tests/README.md">Test Suite README</a> or ask in <a href="https://discord.gg/yourserver">Discord</a></sub>
</p>
