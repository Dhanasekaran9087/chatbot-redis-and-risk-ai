"""
Tests for agent lifecycle manager.

Tests:
- Agent registration and unregistration
- Parent-child relationships
- Resource limit enforcement
- Cascade termination policies
- TTL support
- Circular dependency detection
- Orphan handling
"""

import asyncio
import pytest
from datetime import datetime, timedelta
from uuid import uuid4

from agentic.core.lifecycle_manager import (
    AgentLifecycleManager,
    CascadePolicy,
    CircularDependencyError,
    PermissionDenied,
    ResourceLimitExceeded,
    ResourceLimits,
    SpawnPermission,
)
from agentic.core.types import AgentStatus


@pytest.fixture
async def lifecycle_manager():
    """Create lifecycle manager for testing."""
    manager = AgentLifecycleManager(ttl_check_interval=0.5)
    await manager.start()
    yield manager
    await manager.stop()


@pytest.fixture
async def lifecycle_manager_with_limits():
    """Create lifecycle manager with strict limits."""
    limits = ResourceLimits(
        max_total_agents=5,
        max_agents_per_parent=2,
        max_family_depth=2,
        max_spawn_rate_per_minute=10,
    )
    manager = AgentLifecycleManager(limits, ttl_check_interval=0.5)
    await manager.start()
    yield manager
    await manager.stop()


@pytest.mark.asyncio
async def test_register_agent(lifecycle_manager):
    """Test basic agent registration."""
    agent_id = uuid4()

    await lifecycle_manager.register_agent(
        agent_id=agent_id,
        agent_type="worker",
    )

    info = lifecycle_manager.get_agent_info(agent_id)
    assert info is not None
    assert info.agent_id == agent_id
    assert info.agent_type == "worker"
    assert info.status == AgentStatus.INITIALIZING
    assert info.parent_id is None
    assert info.depth == 0


@pytest.mark.asyncio
async def test_register_duplicate_agent(lifecycle_manager):
    """Test that registering duplicate agent raises error."""
    agent_id = uuid4()

    await lifecycle_manager.register_agent(
        agent_id=agent_id,
        agent_type="worker",
    )

    # Try to register again
    with pytest.raises(Exception):  # LifecycleManagerError
        await lifecycle_manager.register_agent(
            agent_id=agent_id,
            agent_type="worker",
        )


@pytest.mark.asyncio
async def test_parent_child_relationship(lifecycle_manager):
    """Test parent-child relationship creation."""
    parent_id = uuid4()
    child_id = uuid4()

    # Register parent
    await lifecycle_manager.register_agent(
        agent_id=parent_id,
        agent_type="coordinator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Register child with parent
    await lifecycle_manager.register_agent(
        agent_id=child_id,
        agent_type="worker",
        parent_id=parent_id,
    )

    # Verify relationship
    parent_info = lifecycle_manager.get_agent_info(parent_id)
    child_info = lifecycle_manager.get_agent_info(child_id)

    assert child_id in parent_info.children_ids
    assert child_info.parent_id == parent_id
    assert child_info.depth == 1


@pytest.mark.asyncio
async def test_max_total_agents_limit(lifecycle_manager_with_limits):
    """Test maximum total agents limit."""
    agent_ids = []

    # Create agents up to limit (5)
    for i in range(5):
        agent_id = uuid4()
        await lifecycle_manager_with_limits.register_agent(
            agent_id=agent_id,
            agent_type="worker",
        )
        agent_ids.append(agent_id)

    # Try to create one more (should fail)
    with pytest.raises(ResourceLimitExceeded):
        extra_agent_id = uuid4()
        await lifecycle_manager_with_limits.register_agent(
            agent_id=extra_agent_id,
            agent_type="worker",
        )


@pytest.mark.asyncio
async def test_max_agents_per_parent_limit(lifecycle_manager_with_limits):
    """Test maximum agents per parent limit."""
    parent_id = uuid4()

    await lifecycle_manager_with_limits.register_agent(
        agent_id=parent_id,
        agent_type="coordinator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create children up to limit (2)
    child1_id = uuid4()
    await lifecycle_manager_with_limits.register_agent(
        agent_id=child1_id,
        agent_type="worker",
        parent_id=parent_id,
    )

    child2_id = uuid4()
    await lifecycle_manager_with_limits.register_agent(
        agent_id=child2_id,
        agent_type="worker",
        parent_id=parent_id,
    )

    # Try to create one more child (should fail)
    with pytest.raises(ResourceLimitExceeded):
        child3_id = uuid4()
        await lifecycle_manager_with_limits.register_agent(
            agent_id=child3_id,
            agent_type="worker",
            parent_id=parent_id,
        )


@pytest.mark.asyncio
async def test_max_depth_limit(lifecycle_manager_with_limits):
    """Test maximum family depth limit."""
    # Create root
    root_id = uuid4()
    await lifecycle_manager_with_limits.register_agent(
        agent_id=root_id,
        agent_type="orchestrator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create child (depth 1)
    child_id = uuid4()
    await lifecycle_manager_with_limits.register_agent(
        agent_id=child_id,
        agent_type="coordinator",
        parent_id=root_id,
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create grandchild (depth 2 - at limit)
    grandchild_id = uuid4()
    await lifecycle_manager_with_limits.register_agent(
        agent_id=grandchild_id,
        agent_type="worker",
        parent_id=child_id,
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Try to create great-grandchild (depth 3 - should fail)
    with pytest.raises(ResourceLimitExceeded):
        great_grandchild_id = uuid4()
        await lifecycle_manager_with_limits.register_agent(
            agent_id=great_grandchild_id,
            agent_type="worker",
            parent_id=grandchild_id,
        )


@pytest.mark.asyncio
async def test_cascade_all_termination(lifecycle_manager):
    """Test CASCADE_ALL termination policy."""
    parent_id = uuid4()

    await lifecycle_manager.register_agent(
        agent_id=parent_id,
        agent_type="coordinator",
        spawn_permission=SpawnPermission.UNLIMITED,
        cascade_policy=CascadePolicy.CASCADE_ALL,
    )

    # Create children
    child_ids = []
    for i in range(3):
        child_id = uuid4()
        await lifecycle_manager.register_agent(
            agent_id=child_id,
            agent_type="worker",
            parent_id=parent_id,
        )
        child_ids.append(child_id)

    # Verify all exist
    assert len(lifecycle_manager._agents) == 4  # 1 parent + 3 children

    # Terminate parent with cascade
    terminated_ids = await lifecycle_manager.unregister_agent(
        parent_id, cascade=True
    )

    # Should terminate parent + all children
    assert len(terminated_ids) == 4
    assert parent_id in terminated_ids
    for child_id in child_ids:
        assert child_id in terminated_ids

    # Verify all removed
    assert parent_id not in lifecycle_manager._agents
    for child_id in child_ids:
        assert child_id not in lifecycle_manager._agents


@pytest.mark.asyncio
async def test_cascade_none_termination(lifecycle_manager):
    """Test CASCADE_NONE termination policy."""
    parent_id = uuid4()

    await lifecycle_manager.register_agent(
        agent_id=parent_id,
        agent_type="coordinator",
        spawn_permission=SpawnPermission.UNLIMITED,
        cascade_policy=CascadePolicy.CASCADE_NONE,
    )

    # Create children
    child_ids = []
    for i in range(2):
        child_id = uuid4()
        await lifecycle_manager.register_agent(
            agent_id=child_id,
            agent_type="worker",
            parent_id=parent_id,
        )
        child_ids.append(child_id)

    # Terminate parent without cascade
    terminated_ids = await lifecycle_manager.unregister_agent(
        parent_id, cascade=False
    )

    # Should only terminate parent
    assert len(terminated_ids) == 1
    assert parent_id in terminated_ids

    # Children should remain as orphans
    for child_id in child_ids:
        child_info = lifecycle_manager.get_agent_info(child_id)
        assert child_info is not None
        assert child_info.parent_id == parent_id  # Still references terminated parent


@pytest.mark.asyncio
async def test_ttl_expiration(lifecycle_manager):
    """Test TTL expiration."""
    agent_id = uuid4()

    # Register with 1-second TTL
    await lifecycle_manager.register_agent(
        agent_id=agent_id,
        agent_type="worker",
        ttl_seconds=1,
    )

    # Verify agent exists
    info = lifecycle_manager.get_agent_info(agent_id)
    assert info is not None
    assert info.ttl_seconds == 1
    assert info.expires_at is not None

    # Wait for TTL to expire
    await asyncio.sleep(2)

    # Give TTL monitor time to process
    await asyncio.sleep(1)

    # Agent should be removed
    info_after = lifecycle_manager.get_agent_info(agent_id)
    assert info_after is None


@pytest.mark.asyncio
async def test_circular_dependency_detection(lifecycle_manager):
    """Test circular dependency detection."""
    agent_a_id = uuid4()
    agent_b_id = uuid4()

    # Create A
    await lifecycle_manager.register_agent(
        agent_id=agent_a_id,
        agent_type="worker",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create B as child of A
    await lifecycle_manager.register_agent(
        agent_id=agent_b_id,
        agent_type="worker",
        parent_id=agent_a_id,
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Try to make A a child of B (would create cycle)
    # Note: This would require re-parenting A, which we test through _would_create_cycle
    would_cycle = lifecycle_manager._would_create_cycle(agent_a_id, agent_b_id)
    assert would_cycle is True


@pytest.mark.asyncio
async def test_spawn_permission_none(lifecycle_manager):
    """Test spawn permission enforcement."""
    agent_id = uuid4()

    await lifecycle_manager.register_agent(
        agent_id=agent_id,
        agent_type="worker",
        spawn_permission=SpawnPermission.NONE,
    )

    # Check spawn permission
    allowed, reason = await lifecycle_manager.check_spawn_permission(agent_id, count=1)

    assert allowed is False
    assert "no spawn permission" in reason.lower()


@pytest.mark.asyncio
async def test_spawn_rate_limiting(lifecycle_manager):
    """Test spawn rate limiting."""
    # Create lifecycle manager with low rate limit
    limits = ResourceLimits(
        max_total_agents=100,
        max_agents_per_parent=50,
        max_family_depth=5,
        max_spawn_rate_per_minute=5,  # Only 5 per minute
    )
    manager = AgentLifecycleManager(limits)
    await manager.start()

    try:
        parent_id = uuid4()

        await manager.register_agent(
            agent_id=parent_id,
            agent_type="coordinator",
            spawn_permission=SpawnPermission.LIMITED,
        )

        # Spawn up to rate limit
        for i in range(5):
            allowed, _ = await manager.check_spawn_permission(parent_id, count=1)
            assert allowed is True

        # Next spawn should be rate limited
        allowed, reason = await manager.check_spawn_permission(parent_id, count=1)
        assert allowed is False
        assert "rate limit" in reason.lower()

    finally:
        await manager.stop()


@pytest.mark.asyncio
async def test_get_family_tree(lifecycle_manager):
    """Test family tree retrieval."""
    root_id = uuid4()

    await lifecycle_manager.register_agent(
        agent_id=root_id,
        agent_type="orchestrator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create children
    child_ids = []
    for i in range(2):
        child_id = uuid4()
        await lifecycle_manager.register_agent(
            agent_id=child_id,
            agent_type="worker",
            parent_id=root_id,
        )
        child_ids.append(child_id)

    # Get family tree
    tree = lifecycle_manager.get_family_tree(root_id)

    assert tree["agent_id"] == str(root_id)
    assert tree["agent_type"] == "orchestrator"
    assert len(tree["children"]) == 2


@pytest.mark.asyncio
async def test_get_descendants(lifecycle_manager):
    """Test getting all descendants."""
    root_id = uuid4()

    await lifecycle_manager.register_agent(
        agent_id=root_id,
        agent_type="orchestrator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create child
    child_id = uuid4()
    await lifecycle_manager.register_agent(
        agent_id=child_id,
        agent_type="coordinator",
        parent_id=root_id,
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create grandchild
    grandchild_id = uuid4()
    await lifecycle_manager.register_agent(
        agent_id=grandchild_id,
        agent_type="worker",
        parent_id=child_id,
    )

    # Get all descendants
    descendants = lifecycle_manager.get_descendants(root_id)

    assert len(descendants) == 2
    assert child_id in descendants
    assert grandchild_id in descendants


@pytest.mark.asyncio
async def test_get_ancestors(lifecycle_manager):
    """Test getting all ancestors."""
    root_id = uuid4()

    await lifecycle_manager.register_agent(
        agent_id=root_id,
        agent_type="orchestrator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create child
    child_id = uuid4()
    await lifecycle_manager.register_agent(
        agent_id=child_id,
        agent_type="coordinator",
        parent_id=root_id,
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create grandchild
    grandchild_id = uuid4()
    await lifecycle_manager.register_agent(
        agent_id=grandchild_id,
        agent_type="worker",
        parent_id=child_id,
    )

    # Get ancestors of grandchild
    ancestors = lifecycle_manager.get_ancestors(grandchild_id)

    assert len(ancestors) == 2
    assert child_id in ancestors
    assert root_id in ancestors


@pytest.mark.asyncio
async def test_reparent_agent(lifecycle_manager):
    """Test re-parenting an agent (adoption)."""
    parent1_id = uuid4()
    parent2_id = uuid4()
    child_id = uuid4()

    # Create parent1
    await lifecycle_manager.register_agent(
        agent_id=parent1_id,
        agent_type="coordinator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create parent2
    await lifecycle_manager.register_agent(
        agent_id=parent2_id,
        agent_type="coordinator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create child under parent1
    await lifecycle_manager.register_agent(
        agent_id=child_id,
        agent_type="worker",
        parent_id=parent1_id,
    )

    # Verify initial relationship
    child_info = lifecycle_manager.get_agent_info(child_id)
    assert child_info.parent_id == parent1_id

    # Re-parent to parent2
    await lifecycle_manager._reparent_agent(child_id, parent2_id)

    # Verify new relationship
    child_info = lifecycle_manager.get_agent_info(child_id)
    assert child_info.parent_id == parent2_id

    parent1_info = lifecycle_manager.get_agent_info(parent1_id)
    parent2_info = lifecycle_manager.get_agent_info(parent2_id)

    assert child_id not in parent1_info.children_ids
    assert child_id in parent2_info.children_ids


@pytest.mark.asyncio
async def test_statistics(lifecycle_manager):
    """Test lifecycle manager statistics."""
    # Create some agents
    root_id = uuid4()
    await lifecycle_manager.register_agent(
        agent_id=root_id,
        agent_type="orchestrator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    child1_id = uuid4()
    await lifecycle_manager.register_agent(
        agent_id=child1_id,
        agent_type="coordinator",
        parent_id=root_id,
    )

    child2_id = uuid4()
    await lifecycle_manager.register_agent(
        agent_id=child2_id,
        agent_type="worker",
        parent_id=root_id,
        ttl_seconds=300,
    )

    # Get statistics
    stats = lifecycle_manager.get_statistics()

    assert stats["total_agents"] == 3
    assert stats["root_agents"] == 1
    assert stats["agents_with_ttl"] == 1
    assert "by_type" in stats
    assert "by_depth" in stats
    assert "by_status" in stats
