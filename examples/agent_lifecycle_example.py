"""
Comprehensive agent lifecycle management examples.

Demonstrates:
1. Orchestrator creating child agents
2. Children creating grandchildren (multi-level hierarchy)
3. Resource limit enforcement
4. Cascade termination policies
5. TTL (time-to-live) support
6. Agent pools
7. Orphan handling
"""

import asyncio
from uuid import uuid4

from agentic.core.agent_factory import (
    AgentFactory,
    AgentSpecification,
    AgentTemplate,
    get_agent_factory,
)
from agentic.core.base_agent import AgentConfig, BaseAgent
from agentic.core.lifecycle_manager import (
    AgentLifecycleManager,
    CascadePolicy,
    ResourceLimits,
    SpawnPermission,
    get_lifecycle_manager,
)
from agentic.core.agent_pool import AgentPool, PoolConfig, get_pool_manager
from agentic.core.types import AgentCapability, AgentStatus
from agentic.observability.logger import AgenticLogger


# Define concrete agent classes for testing
class WorkerAgent(BaseAgent):
    """Simple worker agent."""

    async def _setup_state_graph(self):
        """Setup state graph."""
        pass

    async def execute_task(self, task_data: dict):
        """Execute a task."""
        self.logger.info(
            "worker_executing_task",
            agent_id=self.agent_id,
            task=task_data.get("name"),
        )
        await asyncio.sleep(0.1)  # Simulate work
        return {"status": "completed", "result": "done"}


class CoordinatorAgent(BaseAgent):
    """Coordinator agent that spawns workers."""

    async def _setup_state_graph(self):
        """Setup state graph."""
        pass

    async def coordinate(self, num_workers: int = 3):
        """Coordinate multiple workers."""
        self.logger.info(
            "coordinator_starting",
            agent_id=self.agent_id,
            num_workers=num_workers,
        )

        # Spawn worker swarm
        workers = await self.spawn_swarm(
            agent_type="worker",
            count=num_workers,
            name_prefix="worker",
        )

        self.logger.info(
            "workers_spawned",
            agent_id=self.agent_id,
            worker_count=len(workers),
        )

        return workers


class OrchestratorAgent(BaseAgent):
    """Top-level orchestrator."""

    async def _setup_state_graph(self):
        """Setup state graph."""
        pass

    async def orchestrate(self):
        """Orchestrate the entire workflow."""
        self.logger.info("orchestrator_starting", agent_id=self.agent_id)

        # Spawn coordinators
        coordinators = await self.spawn_swarm(
            agent_type="coordinator",
            count=3,
            name_prefix="coordinator",
        )

        self.logger.info(
            "coordinators_spawned",
            agent_id=self.agent_id,
            count=len(coordinators),
        )

        # Each coordinator spawns workers (creating grandchildren)
        all_workers = []
        for coordinator in coordinators:
            if hasattr(coordinator, 'coordinate'):
                workers = await coordinator.coordinate(num_workers=2)
                all_workers.extend(workers)

        self.logger.info(
            "orchestration_complete",
            agent_id=self.agent_id,
            total_coordinators=len(coordinators),
            total_workers=len(all_workers),
        )

        return coordinators, all_workers


async def example_basic_lifecycle():
    """Example 1: Basic agent lifecycle with parent-child relationships."""
    logger = AgenticLogger(__name__)
    logger.info("=== Example 1: Basic Lifecycle ===")

    # Initialize lifecycle manager
    lifecycle_manager = get_lifecycle_manager()
    await lifecycle_manager.start()

    # Register agent factory classes
    factory = get_agent_factory()
    factory.register_agent_class("worker", WorkerAgent)
    factory.register_agent_class("coordinator", CoordinatorAgent)
    factory.register_agent_class("orchestrator", OrchestratorAgent)

    # Create orchestrator
    orchestrator_config = AgentConfig(
        name="orchestrator",
        description="Top-level orchestrator",
        agent_type="orchestrator",
    )
    orchestrator = OrchestratorAgent(orchestrator_config)

    # Register with lifecycle manager
    await lifecycle_manager.register_agent(
        agent_id=orchestrator.agent_id,
        agent_type="orchestrator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Create child agent
    child = await orchestrator.spawn_child(
        agent_type="worker",
        name="child_worker_1",
    )

    logger.info(
        "child_created",
        parent_id=orchestrator.agent_id,
        child_id=child.agent_id if hasattr(child, 'agent_id') else None,
    )

    # Get family tree
    tree = lifecycle_manager.get_family_tree(orchestrator.agent_id)
    logger.info("family_tree", tree=tree)

    # Cleanup
    await lifecycle_manager.unregister_agent(orchestrator.agent_id, cascade=True)

    logger.info("=== Example 1 Complete ===\n")


async def example_multi_level_hierarchy():
    """Example 2: Orchestrator -> Coordinators -> Workers (3 levels)."""
    logger = AgenticLogger(__name__)
    logger.info("=== Example 2: Multi-Level Hierarchy ===")

    lifecycle_manager = get_lifecycle_manager()
    await lifecycle_manager.start()

    factory = get_agent_factory()
    factory.register_agent_class("worker", WorkerAgent)
    factory.register_agent_class("coordinator", CoordinatorAgent)
    factory.register_agent_class("orchestrator", OrchestratorAgent)

    # Create orchestrator
    orchestrator_config = AgentConfig(
        name="orchestrator",
        description="Top-level orchestrator",
        agent_type="orchestrator",
    )
    orchestrator = OrchestratorAgent(orchestrator_config)

    # Register with lifecycle manager
    await lifecycle_manager.register_agent(
        agent_id=orchestrator.agent_id,
        agent_type="orchestrator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Orchestrate (creates 3 coordinators, each with 2 workers = 6 workers total)
    coordinators, workers = await orchestrator.orchestrate()

    logger.info(
        "hierarchy_created",
        orchestrator_id=orchestrator.agent_id,
        coordinators=len(coordinators),
        workers=len(workers),
    )

    # Get family tree
    tree = lifecycle_manager.get_family_tree(orchestrator.agent_id)
    logger.info("family_tree", tree=tree)

    # Get statistics
    stats = lifecycle_manager.get_statistics()
    logger.info("lifecycle_statistics", stats=stats)

    # Cleanup
    terminated_ids = await lifecycle_manager.unregister_agent(
        orchestrator.agent_id, cascade=True
    )
    logger.info("terminated_agents", count=len(terminated_ids))

    logger.info("=== Example 2 Complete ===\n")


async def example_resource_limits():
    """Example 3: Resource limit enforcement."""
    logger = AgenticLogger(__name__)
    logger.info("=== Example 3: Resource Limits ===")

    # Create lifecycle manager with strict limits
    limits = ResourceLimits(
        max_total_agents=10,
        max_agents_per_parent=3,
        max_family_depth=2,
        max_spawn_rate_per_minute=20,
    )

    lifecycle_manager = AgentLifecycleManager(limits)
    await lifecycle_manager.start()

    factory = get_agent_factory()
    factory.register_agent_class("worker", WorkerAgent)

    # Create parent
    parent_config = AgentConfig(
        name="parent",
        description="Parent agent",
        agent_type="worker",
    )
    parent = WorkerAgent(parent_config)

    await lifecycle_manager.register_agent(
        agent_id=parent.agent_id,
        agent_type="worker",
        spawn_permission=SpawnPermission.LIMITED,
    )

    # Try to spawn within limits (should succeed)
    logger.info("spawning_within_limits")
    try:
        children = await parent.spawn_swarm(
            agent_type="worker",
            count=3,  # At limit
        )
        logger.info("spawn_succeeded", count=len(children))
    except Exception as e:
        logger.error("spawn_failed", error=str(e))

    # Try to exceed parent child limit (should fail)
    logger.info("attempting_to_exceed_parent_limit")
    try:
        extra_child = await parent.spawn_child(
            agent_type="worker",
            name="extra",
        )
        logger.warning("unexpected_success")
    except Exception as e:
        logger.info("spawn_blocked_as_expected", reason=str(e))

    # Try to exceed depth limit
    logger.info("attempting_to_exceed_depth_limit")
    if children:
        first_child = children[0]
        try:
            # First child spawns grandchild (depth 2 - should succeed)
            grandchild = await first_child.spawn_child(
                agent_type="worker",
                name="grandchild",
            )
            logger.info("grandchild_created")

            # Grandchild tries to spawn (depth 3 - should fail)
            if hasattr(grandchild, 'spawn_child'):
                great_grandchild = await grandchild.spawn_child(
                    agent_type="worker",
                    name="great_grandchild",
                )
                logger.warning("unexpected_depth_exceeded")
        except Exception as e:
            logger.info("depth_limit_enforced", reason=str(e))

    stats = lifecycle_manager.get_statistics()
    logger.info("final_statistics", stats=stats)

    # Cleanup
    await lifecycle_manager.unregister_agent(parent.agent_id, cascade=True)

    logger.info("=== Example 3 Complete ===\n")


async def example_cascade_termination():
    """Example 4: Cascade termination policies."""
    logger = AgenticLogger(__name__)
    logger.info("=== Example 4: Cascade Termination ===")

    lifecycle_manager = get_lifecycle_manager()
    await lifecycle_manager.start()

    factory = get_agent_factory()
    factory.register_agent_class("worker", WorkerAgent)

    # Test CASCADE_ALL (default)
    logger.info("testing_cascade_all")

    parent1_config = AgentConfig(
        name="parent1",
        description="Parent with CASCADE_ALL",
        agent_type="worker",
    )
    parent1 = WorkerAgent(parent1_config)

    await lifecycle_manager.register_agent(
        agent_id=parent1.agent_id,
        agent_type="worker",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Spawn children
    children1 = await parent1.spawn_swarm(agent_type="worker", count=3)
    logger.info("created_children_for_cascade_all", count=len(children1))

    initial_count = lifecycle_manager.get_statistics()["total_agents"]
    logger.info("agents_before_cascade", count=initial_count)

    # Terminate parent (should cascade to all children)
    terminated_ids = await lifecycle_manager.unregister_agent(
        parent1.agent_id, cascade=True
    )

    final_count = lifecycle_manager.get_statistics()["total_agents"]
    logger.info(
        "cascade_all_result",
        terminated=len(terminated_ids),
        remaining=final_count,
    )

    # Test CASCADE_NONE
    logger.info("testing_cascade_none")

    parent2_config = AgentConfig(
        name="parent2",
        description="Parent with CASCADE_NONE",
        agent_type="worker",
    )
    parent2 = WorkerAgent(parent2_config)

    await lifecycle_manager.register_agent(
        agent_id=parent2.agent_id,
        agent_type="worker",
        spawn_permission=SpawnPermission.UNLIMITED,
        cascade_policy=CascadePolicy.CASCADE_NONE,
    )

    # Spawn children with CASCADE_NONE policy
    # Note: Need to manually set cascade policy per child in real implementation
    children2 = await parent2.spawn_swarm(agent_type="worker", count=2)
    logger.info("created_children_for_cascade_none", count=len(children2))

    before = lifecycle_manager.get_statistics()["total_agents"]

    # Terminate parent (children should remain as orphans)
    terminated_ids = await lifecycle_manager.unregister_agent(
        parent2.agent_id, cascade=False
    )

    after = lifecycle_manager.get_statistics()["total_agents"]
    logger.info(
        "cascade_none_result",
        terminated=len(terminated_ids),
        before=before,
        after=after,
    )

    # Cleanup orphans
    for child in children2:
        if hasattr(child, 'agent_id'):
            try:
                await lifecycle_manager.unregister_agent(child.agent_id, cascade=True)
            except:
                pass

    logger.info("=== Example 4 Complete ===\n")


async def example_ttl_support():
    """Example 5: Time-to-live (TTL) support."""
    logger = AgenticLogger(__name__)
    logger.info("=== Example 5: TTL Support ===")

    lifecycle_manager = get_lifecycle_manager()
    await lifecycle_manager.start()

    factory = get_agent_factory()
    factory.register_agent_class("worker", WorkerAgent)

    # Create temporary agent with 3-second TTL
    temp_config = AgentConfig(
        name="temporary_agent",
        description="Agent with TTL",
        agent_type="worker",
    )
    temp_agent = WorkerAgent(temp_config)

    await lifecycle_manager.register_agent(
        agent_id=temp_agent.agent_id,
        agent_type="worker",
        ttl_seconds=3,  # 3 second TTL
    )

    logger.info("temporary_agent_created", agent_id=temp_agent.agent_id, ttl_seconds=3)

    # Check it exists
    info = lifecycle_manager.get_agent_info(temp_agent.agent_id)
    logger.info("agent_info", expires_at=info.expires_at if info else None)

    # Wait for TTL to expire
    logger.info("waiting_for_ttl_expiration")
    await asyncio.sleep(4)

    # Check if it was automatically terminated
    info_after = lifecycle_manager.get_agent_info(temp_agent.agent_id)
    logger.info(
        "ttl_expiration_result",
        still_exists=info_after is not None,
    )

    logger.info("=== Example 5 Complete ===\n")


async def example_agent_pools():
    """Example 6: Agent pools for reusable agents."""
    logger = AgenticLogger(__name__)
    logger.info("=== Example 6: Agent Pools ===")

    lifecycle_manager = get_lifecycle_manager()
    await lifecycle_manager.start()

    factory = get_agent_factory()
    factory.register_agent_class("worker", WorkerAgent)
    pool_manager = get_pool_manager()

    # Create pool template
    template_spec = AgentSpecification(
        agent_type="worker",
        capabilities=[],
        config={},
    )

    # Create agent pool
    pool_config = PoolConfig(
        min_size=3,
        max_size=10,
        idle_timeout_seconds=60,
        auto_scale=True,
    )

    pool = await pool_manager.create_pool(
        pool_name="worker_pool",
        agent_type="worker",
        template_spec=template_spec,
        config=pool_config,
    )

    logger.info("pool_created", stats=pool.get_statistics())

    # Acquire agents from pool
    agent1 = await pool.acquire()
    agent2 = await pool.acquire()
    logger.info("agents_acquired", count=2)

    stats = pool.get_statistics()
    logger.info("pool_after_acquire", stats=stats)

    # Release agents back to pool
    await pool.release(agent1)
    await pool.release(agent2)
    logger.info("agents_released", count=2)

    stats = pool.get_statistics()
    logger.info("pool_after_release", stats=stats)

    # Cleanup
    await pool_manager.remove_pool("worker_pool")

    logger.info("=== Example 6 Complete ===\n")


async def example_orphan_handling():
    """Example 7: Orphan agent handling and adoption."""
    logger = AgenticLogger(__name__)
    logger.info("=== Example 7: Orphan Handling ===")

    lifecycle_manager = get_lifecycle_manager()
    await lifecycle_manager.start()

    factory = get_agent_factory()
    factory.register_agent_class("worker", WorkerAgent)

    # Create parent and children
    parent_config = AgentConfig(
        name="parent",
        description="Parent agent",
        agent_type="worker",
    )
    parent = WorkerAgent(parent_config)

    await lifecycle_manager.register_agent(
        agent_id=parent.agent_id,
        agent_type="worker",
        spawn_permission=SpawnPermission.UNLIMITED,
        cascade_policy=CascadePolicy.ORPHAN_ADOPT,
    )

    # Create grandparent
    grandparent_config = AgentConfig(
        name="grandparent",
        description="Grandparent agent",
        agent_type="worker",
    )
    grandparent = WorkerAgent(grandparent_config)

    await lifecycle_manager.register_agent(
        agent_id=grandparent.agent_id,
        agent_type="worker",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Manually set parent relationship
    await lifecycle_manager._reparent_agent(parent.agent_id, grandparent.agent_id)

    # Parent spawns children
    children = await parent.spawn_swarm(agent_type="worker", count=2)
    logger.info("children_created", count=len(children))

    # Get family tree before
    tree_before = lifecycle_manager.get_family_tree(grandparent.agent_id)
    logger.info("family_tree_before_orphaning", tree=tree_before)

    # Terminate parent with ORPHAN_ADOPT policy (children should be adopted by grandparent)
    await lifecycle_manager.unregister_agent(parent.agent_id, cascade=True)

    # Get family tree after
    tree_after = lifecycle_manager.get_family_tree(grandparent.agent_id)
    logger.info("family_tree_after_adoption", tree=tree_after)

    # Cleanup
    await lifecycle_manager.unregister_agent(grandparent.agent_id, cascade=True)

    logger.info("=== Example 7 Complete ===\n")


async def main():
    """Run all lifecycle examples."""
    await example_basic_lifecycle()
    await example_multi_level_hierarchy()
    await example_resource_limits()
    await example_cascade_termination()
    await example_ttl_support()
    await example_agent_pools()
    await example_orphan_handling()

    # Final cleanup
    lifecycle_manager = get_lifecycle_manager()
    await lifecycle_manager.stop()

    pool_manager = get_pool_manager()
    await pool_manager.stop_all()

    print("\n✅ All lifecycle examples completed successfully!")


if __name__ == "__main__":
    asyncio.run(main())
