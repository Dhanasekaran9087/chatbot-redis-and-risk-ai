#!/usr/bin/env python3
"""
Verification script for Agentic AI Framework installation.
"""

def verify_installation():
    """Verify all core components can be imported."""
    print("=" * 60)
    print("Agentic AI Framework - Installation Verification")
    print("=" * 60)

    components = []

    # Test Core Components
    try:
        from agentic.core.lifecycle_manager import AgentLifecycleManager
        components.append(("✓", "Core - Lifecycle Manager"))
    except ImportError as e:
        components.append(("✗", f"Core - Lifecycle Manager: {e}"))

    try:
        from agentic.core.base_agent import BaseAgent
        components.append(("✓", "Core - Base Agent"))
    except ImportError as e:
        components.append(("✗", f"Core - Base Agent: {e}"))

    try:
        from agentic.memory.memory_manager import MemoryManager
        components.append(("✓", "Memory System - Memory Manager"))
    except ImportError as e:
        components.append(("✗", f"Memory System - Memory Manager: {e}"))

    try:
        from agentic.communication.message_bus import MessageBus
        components.append(("✓", "Communication - Message Bus"))
    except ImportError as e:
        components.append(("✗", f"Communication - Message Bus: {e}"))

    try:
        from agentic.communication.a2a_protocol import A2AMessage
        components.append(("✓", "Communication - A2A Protocol"))
    except ImportError as e:
        components.append(("✗", f"Communication - A2A Protocol: {e}"))

    try:
        from agentic.tools.tool_registry import ToolRegistry
        components.append(("✓", "Tool System - Tool Registry"))
    except ImportError as e:
        components.append(("✗", f"Tool System - Tool Registry: {e}"))

    try:
        from agentic.core.agent_factory import AgentFactory
        components.append(("✓", "Core - Agent Factory"))
    except ImportError as e:
        components.append(("✗", f"Core - Agent Factory: {e}"))

    try:
        from agentic.core.registry import AgentRegistry
        components.append(("✓", "Core - Agent Registry"))
    except ImportError as e:
        components.append(("✗", f"Core - Agent Registry: {e}"))

    # Print results
    print()
    for symbol, component in components:
        print(f"{symbol} {component}")

    print()
    print("=" * 60)

    # Summary
    success_count = sum(1 for s, _ in components if s == "✓")
    total_count = len(components)

    if success_count == total_count:
        print(f"SUCCESS: All {total_count} components imported successfully!")
        print("=" * 60)
        print()
        print("Next steps:")
        print("  1. Run tests: pytest -v")
        print("  2. Run specific tests: pytest tests/test_lifecycle_manager.py -v")
        print("  3. Check coverage: pytest --cov=src")
        return True
    else:
        print(f"PARTIAL: {success_count}/{total_count} components imported")
        print("=" * 60)
        print()
        print("Some components failed to import.")
        print("Check the error messages above.")
        return False

    print("=" * 60)

if __name__ == "__main__":
    verify_installation()
