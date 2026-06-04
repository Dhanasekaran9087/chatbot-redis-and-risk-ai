# Contributing Guide

Thank you for your interest in contributing to the Agentic AI Framework! This guide will help you get started.

---

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Setup](#development-setup)
- [Making Changes](#making-changes)
- [Pull Request Process](#pull-request-process)
- [Coding Standards](#coding-standards)
- [Testing Guidelines](#testing-guidelines)
- [Documentation](#documentation)

---

## Code of Conduct

We are committed to providing a welcoming and inclusive experience for everyone. Please:

- Be respectful and considerate
- Welcome newcomers and help them learn
- Focus on what is best for the community
- Show empathy towards other community members

---

## Getting Started

### Prerequisites

- Python 3.11 or higher
- Git
- Virtual environment tool (venv, conda, or poetry)

### Fork and Clone

1. Fork the repository on GitHub
2. Clone your fork locally:

```bash
git clone https://github.com/YOUR_USERNAME/agentic_ai_framework.git
cd agentic_ai_framework
```

3. Add the upstream remote:

```bash
git remote add upstream https://github.com/ORIGINAL_OWNER/agentic_ai_framework.git
```

---

## Development Setup

### Create Virtual Environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### Install Dependencies

```bash
# Install all dependencies including dev tools
pip install -e ".[dev]"

# Or using requirements files
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### Verify Installation

```bash
# Run tests to verify setup
python -m pytest tests/ -v

# Check code style
python -m flake8 src/
python -m mypy src/
```

---

## Making Changes

### Create a Branch

Always create a feature branch for your changes:

```bash
# Sync with upstream
git fetch upstream
git checkout main
git merge upstream/main

# Create feature branch
git checkout -b feature/your-feature-name
```

### Branch Naming Convention

- `feature/` - New features
- `fix/` - Bug fixes
- `docs/` - Documentation changes
- `refactor/` - Code refactoring
- `test/` - Test additions or fixes

### Commit Messages

Follow conventional commit format:

```
type(scope): description

[optional body]

[optional footer]
```

**Types:**
- `feat` - New feature
- `fix` - Bug fix
- `docs` - Documentation
- `style` - Formatting (no code change)
- `refactor` - Code restructuring
- `test` - Adding tests
- `chore` - Maintenance tasks

**Examples:**

```bash
feat(memory): add semantic search with embeddings
fix(broker): resolve race condition in message delivery
docs(api): update API reference for ToolManager
test(security): add tests for JWT expiration
```

---

## Pull Request Process

### Before Submitting

1. **Sync with upstream:**
   ```bash
   git fetch upstream
   git rebase upstream/main
   ```

2. **Run all tests:**
   ```bash
   python -m pytest tests/ -v
   ```

3. **Check code style:**
   ```bash
   python -m flake8 src/
   python -m black src/ --check
   python -m mypy src/
   ```

4. **Update documentation** if needed

### Creating the PR

1. Push your branch:
   ```bash
   git push origin feature/your-feature-name
   ```

2. Open a Pull Request on GitHub

3. Fill out the PR template:
   - Clear description of changes
   - Link to related issues
   - Test plan
   - Screenshots (if UI changes)

### Review Process

- PRs require at least one approval
- Address review comments promptly
- Keep PRs focused and reasonably sized
- Squash commits if requested

---

## Coding Standards

### Python Style

We follow PEP 8 with these additions:

```python
# Use type hints
def process_task(self, task: Dict[str, Any]) -> TaskResult:
    pass

# Use docstrings for public APIs
async def send_message(
    self,
    recipient: UUID,
    payload: Dict[str, Any],
    priority: MessagePriority = MessagePriority.MEDIUM,
) -> bool:
    """
    Send a message to another agent.

    Args:
        recipient: Target agent ID
        payload: Message content
        priority: Message priority level

    Returns:
        True if message was sent successfully

    Raises:
        CommunicationError: If sending fails
    """
    pass
```

### Import Order

```python
# Standard library
import asyncio
from datetime import datetime
from typing import Any, Dict, List, Optional

# Third-party
from pydantic import BaseModel
import pytest

# Local
from agentic.core.base_agent import BaseAgent
from agentic.memory.base_memory import MemoryEntry
```

### Naming Conventions

| Type | Convention | Example |
|------|------------|---------|
| Classes | PascalCase | `MessageBroker` |
| Functions | snake_case | `send_message` |
| Constants | UPPER_SNAKE | `MAX_RETRIES` |
| Private | _prefix | `_internal_method` |
| Protected | _prefix | `_process_queue` |

---

## Testing Guidelines

### Test Structure

```
tests/
├── unit/                 # Unit tests
│   ├── test_memory.py
│   └── test_tools.py
├── integration/          # Integration tests
│   └── test_multi_agent.py
├── conftest.py          # Shared fixtures
└── README.md            # Test documentation
```

### Writing Tests

```python
import pytest
from uuid import uuid4

@pytest.mark.asyncio
async def test_agent_initialization():
    """Test that agent initializes correctly."""
    config = AgentConfig(
        name="test-agent",
        description="Test agent",
        agent_type="worker"
    )

    agent = TestAgent(config)
    await agent.initialize()

    assert agent.state.status == AgentStatus.READY
    assert agent.metadata.name == "test-agent"
```

### Test Coverage

- Aim for 80%+ code coverage
- Test edge cases and error conditions
- Include both positive and negative tests

```bash
# Run with coverage
python -m pytest tests/ --cov=src --cov-report=html
```

---

## Documentation

### Docstring Format

Use Google-style docstrings:

```python
def calculate_relevance(
    self,
    query: str,
    content: str,
    boost_recent: bool = True
) -> float:
    """
    Calculate relevance score between query and content.

    Uses TF-IDF based scoring with optional recency boost.

    Args:
        query: Search query string
        content: Content to score against
        boost_recent: Whether to boost recent content

    Returns:
        Relevance score between 0.0 and 1.0

    Raises:
        ValueError: If query is empty

    Example:
        >>> score = memory.calculate_relevance("python", "Python programming")
        >>> print(f"Score: {score:.2f}")
        Score: 0.85
    """
    pass
```

### Updating Documentation

When making changes:

1. Update relevant docstrings
2. Update API reference if public API changes
3. Add examples for new features
4. Update CHANGELOG.md

---

## Getting Help

- **Questions**: Open a GitHub Discussion
- **Bugs**: Open a GitHub Issue
- **Security**: Email security@example.com

---

## Recognition

Contributors are recognized in:
- CHANGELOG.md for significant contributions
- README.md contributors section
- Release notes

Thank you for contributing!

---

[← Back to Index](INDEX.md)
