"""
Example demonstrating fault recovery and time-travel debugging.

Shows:
- Checkpoint creation
- Automatic recovery from failures
- Time-travel debugging
- Execution replay
"""

import asyncio
from datetime import datetime

from agentic.agents.simple_agent import SimpleAgent
from agentic.core.base_agent import AgentConfig
from agentic.core.types import AgentCapability
from agentic.observability.logger import AgenticLogger
from agentic.recovery.checkpoint_manager import CheckpointManager, FileCheckpointStorage
from agentic.recovery.recovery_manager import RecoveryManager
from agentic.recovery.time_travel import ExecutionEventType, TimeTravelDebugger


async def example_checkpoint_and_recovery():
    """Example of checkpointing and recovery."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="checkpoint_and_recovery")

    # Create agent
    config = AgentConfig(
        name="ResilientAgent",
        description="Agent with fault recovery",
        agent_type="simple",
        capabilities=[AgentCapability.EXECUTION],
    )

    agent = SimpleAgent(config)
    await agent.initialize()

    # Setup checkpoint manager
    storage = FileCheckpointStorage()
    checkpoint_mgr = CheckpointManager(storage)

    # Execute task and create checkpoint
    task1_result = await agent.execute_task(
        task_id="task_1",
        task_data={"input": "First task"},
    )

    logger.info("task_completed", task_id="task_1", success=task1_result.success)

    # Create checkpoint after successful task
    checkpoint1 = await checkpoint_mgr.create_checkpoint(
        agent_id=agent.agent_id,
        state_data=agent.get_snapshot(),
        tags=["after_task_1"],
    )

    logger.info("checkpoint_created", checkpoint_id=checkpoint1.checkpoint_id)

    # Execute another task
    task2_result = await agent.execute_task(
        task_id="task_2",
        task_data={"input": "Second task"},
    )

    logger.info("task_completed", task_id="task_2", success=task2_result.success)

    # Create second checkpoint
    checkpoint2 = await checkpoint_mgr.create_checkpoint(
        agent_id=agent.agent_id,
        state_data=agent.get_snapshot(),
        tags=["after_task_2"],
    )

    logger.info("checkpoint_created", checkpoint_id=checkpoint2.checkpoint_id)

    # List all checkpoints
    checkpoints = await checkpoint_mgr.list_checkpoints(agent.agent_id)
    logger.info("checkpoints_listed", count=len(checkpoints))

    # Simulate failure and recovery
    logger.info("simulating_failure")

    # Setup recovery manager
    recovery_mgr = RecoveryManager(checkpoint_mgr)

    # Register recovery callback
    async def recovery_callback(checkpoint):
        logger.info("recovering_from_checkpoint", checkpoint_id=checkpoint.checkpoint_id)
        # In real scenario, would restore agent state
        # For now, just log
        return True

    recovery_mgr.register_recovery_callback(agent.agent_id, recovery_callback)

    # Attempt recovery
    success = await recovery_mgr.recover_agent(
        agent.agent_id,
        checkpoint_id=checkpoint2.checkpoint_id,
    )

    logger.info("recovery_completed", success=success)

    # Get recovery history
    history = recovery_mgr.get_recovery_history(agent.agent_id)
    logger.info("recovery_history", event_count=len(history))

    await agent.terminate()


async def example_time_travel_debugging():
    """Example of time-travel debugging."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="time_travel_debugging")

    # Create agent
    config = AgentConfig(
        name="DebuggableAgent",
        description="Agent with time-travel debugging",
        agent_type="simple",
        capabilities=[AgentCapability.EXECUTION],
    )

    agent = SimpleAgent(config)
    await agent.initialize()

    # Initialize time-travel debugger
    debugger = TimeTravelDebugger()

    # Start recording
    timeline = debugger.start_recording(
        agent_id=agent.agent_id,
        name="Example Execution",
        description="Demonstration of time-travel debugging",
    )

    logger.info("recording_started", timeline_id=timeline.timeline_id)

    # Record events
    debugger.record_event(
        timeline_id=timeline.timeline_id,
        event_type=ExecutionEventType.AGENT_INITIALIZED,
        data={"agent_name": agent.metadata.name},
        state_after=agent.get_snapshot(),
    )

    # Execute task with decision point
    debugger.record_event(
        timeline_id=timeline.timeline_id,
        event_type=ExecutionEventType.TASK_STARTED,
        data={"task_id": "task_1", "input": "Process data"},
        state_before=agent.get_snapshot(),
        is_decision_point=True,
        decision_data={"decision": "start_processing"},
    )

    task_result = await agent.execute_task(
        task_id="task_1",
        task_data={"input": "Process data"},
    )

    debugger.record_event(
        timeline_id=timeline.timeline_id,
        event_type=ExecutionEventType.TASK_COMPLETED,
        data={"task_id": "task_1", "result": task_result.result},
        state_after=agent.get_snapshot(),
    )

    # Stop recording
    debugger.stop_recording(timeline.timeline_id)

    logger.info("recording_stopped", event_count=len(timeline.events))

    # Get decision points
    decision_points = timeline.get_decision_points()
    logger.info("decision_points_found", count=len(decision_points))

    # Visualize execution path
    visualization = debugger.visualize_execution_path(timeline.timeline_id)
    logger.info("visualization_created", nodes=len(visualization["nodes"]))

    # Export debug session
    debugger.export_debug_session(
        timeline.timeline_id,
        "debug_session_export.json",
    )

    logger.info("debug_session_exported", file="debug_session_export.json")

    # Create a branch for "what-if" analysis
    if decision_points:
        first_decision = decision_points[0]
        branch_timeline = await debugger.replay_from(
            timeline_id=timeline.timeline_id,
            checkpoint_event_id=first_decision.event_id,
            modified_inputs={"input": "Different data"},
        )

        logger.info(
            "branch_created",
            branch_timeline_id=branch_timeline.timeline_id,
            branched_from=first_decision.event_id,
        )

    await agent.terminate()


async def main():
    """Run all examples."""
    await example_checkpoint_and_recovery()
    print("\n" + "=" * 60 + "\n")

    await example_time_travel_debugging()


if __name__ == "__main__":
    asyncio.run(main())
