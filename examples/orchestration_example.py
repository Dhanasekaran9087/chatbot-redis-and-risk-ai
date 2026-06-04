"""
Example demonstrating the orchestration layer.

Shows:
- Creating execution graphs
- Sequential workflows
- Conditional routing
- Parallel execution
- Human-in-the-loop
- Map-reduce pattern
- Saga pattern
"""

import asyncio
from uuid import uuid4

from agentic.core.types import AgentCapability
from agentic.observability.logger import AgenticLogger
from agentic.orchestration.execution_graph import ExecutionGraphBuilder
from agentic.orchestration.state_manager import StateManager
from agentic.orchestration.workflow_coordinator import WorkflowCoordinator
from agentic.orchestration.workflow_engine import WorkflowDefinition, WorkflowEngine, WorkflowPattern


async def example_sequential_workflow():
    """Example of a sequential workflow."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="sequential_workflow")

    # Create workflow engine
    engine = WorkflowEngine()

    # Build execution graph
    builder = ExecutionGraphBuilder(
        name="Data Processing Pipeline",
        description="Sequential data processing workflow",
    )

    # Define step handlers
    async def extract_handler(state: dict):
        logger.info("executing_step", step="extract")
        state["extracted_data"] = {"records": 100, "source": "database"}
        return state

    async def transform_handler(state: dict):
        logger.info("executing_step", step="transform")
        extracted = state.get("extracted_data", {})
        state["transformed_data"] = {
            "processed_records": extracted.get("records", 0),
            "format": "normalized",
        }
        return state

    async def load_handler(state: dict):
        logger.info("executing_step", step="load")
        transformed = state.get("transformed_data", {})
        state["load_result"] = {
            "status": "success",
            "records_loaded": transformed.get("processed_records", 0),
        }
        return state

    # Build graph
    builder.add_task_node("extract", "Extract Data", extract_handler)
    builder.add_task_node("transform", "Transform Data", transform_handler)
    builder.add_task_node("load", "Load Data", load_handler)

    builder.connect("extract", "transform")
    builder.connect("transform", "load")

    builder.set_entry("extract")
    builder.set_exit("load")

    graph = builder.build()

    # Create workflow
    workflow = WorkflowDefinition(
        name="ETL Pipeline",
        pattern=WorkflowPattern.SEQUENTIAL,
        graph=graph,
    )

    engine.register_workflow(workflow)

    # Execute workflow
    execution = await engine.execute_workflow(
        workflow_id=workflow.workflow_id,
        input_data={"source": "production_db"},
    )

    logger.info(
        "workflow_completed",
        execution_id=execution.execution_id,
        status=execution.state.status.value,
        result=execution.result,
    )


async def example_conditional_workflow():
    """Example of a workflow with conditional routing."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="conditional_workflow")

    builder = ExecutionGraphBuilder(
        name="Conditional Processing",
        description="Workflow with conditional branching",
    )

    # Step handlers
    async def check_handler(state: dict):
        logger.info("executing_step", step="check")
        value = state.get("input_value", 0)
        state["check_result"] = value > 50
        return state

    async def high_value_handler(state: dict):
        logger.info("executing_step", step="high_value")
        state["processing_type"] = "premium"
        return state

    async def low_value_handler(state: dict):
        logger.info("executing_step", step="low_value")
        state["processing_type"] = "standard"
        return state

    async def finalize_handler(state: dict):
        logger.info("executing_step", step="finalize")
        state["status"] = "completed"
        return state

    # Build graph
    builder.add_decision_node("check", "Check Value", check_handler)
    builder.add_task_node("high_value", "High Value Processing", high_value_handler)
    builder.add_task_node("low_value", "Low Value Processing", low_value_handler)
    builder.add_task_node("finalize", "Finalize", finalize_handler)

    # Conditional routing
    async def should_go_high(state: dict):
        return state.get("check_result", False)

    builder.connect_conditional("check", "high_value", should_go_high, label="value > 50")
    builder.connect("check", "low_value", label="value <= 50")
    builder.connect("high_value", "finalize")
    builder.connect("low_value", "finalize")

    builder.set_entry("check")
    builder.set_exit("finalize")

    graph = builder.build()

    # Visualize graph
    graph_dict = graph.to_dict()
    logger.info("graph_structure", graph=graph_dict)


async def example_parallel_workflow():
    """Example of parallel execution."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="parallel_workflow")

    builder = ExecutionGraphBuilder(
        name="Parallel Processing",
        description="Execute multiple tasks in parallel",
    )

    # Parallel task handlers
    async def task_a(state: dict):
        logger.info("executing_parallel_task", task="A")
        await asyncio.sleep(0.1)
        return {"task_a": "completed"}

    async def task_b(state: dict):
        logger.info("executing_parallel_task", task="B")
        await asyncio.sleep(0.1)
        return {"task_b": "completed"}

    async def task_c(state: dict):
        logger.info("executing_parallel_task", task="C")
        await asyncio.sleep(0.1)
        return {"task_c": "completed"}

    async def merge_handler(state: dict):
        logger.info("executing_step", step="merge")
        state["all_results"] = {
            "a": state.get("task_a"),
            "b": state.get("task_b"),
            "c": state.get("task_c"),
        }
        return state

    # Build graph
    builder.add_parallel_node("task_a", "Task A")
    builder.add_parallel_node("task_b", "Task B")
    builder.add_parallel_node("task_c", "Task C")
    builder.add_task_node("merge", "Merge Results", merge_handler)

    builder.connect("task_a", "merge")
    builder.connect("task_b", "merge")
    builder.connect("task_c", "merge")

    builder.set_entry("task_a")
    builder.set_exit("merge")

    graph = builder.build()

    workflow = WorkflowDefinition(
        name="Parallel Tasks",
        pattern=WorkflowPattern.PARALLEL,
        graph=graph,
    )

    engine = WorkflowEngine()
    engine.register_workflow(workflow)

    execution = await engine.execute_workflow(
        workflow_id=workflow.workflow_id,
        input_data={},
    )

    logger.info(
        "parallel_workflow_completed",
        execution_id=execution.execution_id,
    )


async def example_human_in_loop_workflow():
    """Example of human-in-the-loop workflow."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="human_in_loop")

    engine = WorkflowEngine()
    builder = ExecutionGraphBuilder(
        name="Approval Workflow",
        description="Workflow requiring human approval",
    )

    # Step handlers
    async def process_handler(state: dict):
        logger.info("executing_step", step="process")
        state["processing_complete"] = True
        state["requires_approval"] = True
        return state

    async def finalize_handler(state: dict):
        logger.info("executing_step", step="finalize")
        state["finalized"] = True
        return state

    # Build graph
    builder.add_task_node("process", "Process Data", process_handler)
    builder.add_human_node("approval", "Human Approval", description="Review results")
    builder.add_task_node("finalize", "Finalize", finalize_handler)

    builder.connect("process", "approval")
    builder.connect("approval", "finalize")

    builder.set_entry("process")
    builder.set_exit("finalize")

    graph = builder.build()

    workflow = WorkflowDefinition(
        name="Approval Required",
        pattern=WorkflowPattern.HUMAN_IN_LOOP,
        graph=graph,
    )

    engine.register_workflow(workflow)

    # Start execution (will pause at human task)
    logger.info("starting_workflow_with_human_task")

    # Get pending human tasks
    pending_tasks = engine.get_pending_human_tasks()
    logger.info("pending_human_tasks", count=len(pending_tasks))


async def example_saga_workflow():
    """Example of saga pattern for distributed transactions."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="saga_pattern")

    engine = WorkflowEngine()
    builder = ExecutionGraphBuilder(
        name="Distributed Transaction",
        description="Saga pattern with compensation",
    )

    # Transaction steps
    async def reserve_inventory(state: dict):
        logger.info("executing_saga_step", step="reserve_inventory")
        state["inventory_reserved"] = True
        return state

    async def charge_payment(state: dict):
        logger.info("executing_saga_step", step="charge_payment")
        state["payment_charged"] = True
        # Simulate failure
        if state.get("simulate_failure"):
            raise Exception("Payment processing failed")
        return state

    async def ship_order(state: dict):
        logger.info("executing_saga_step", step="ship_order")
        state["order_shipped"] = True
        return state

    # Compensation handlers
    async def compensate_inventory(result):
        logger.info("compensating", step="inventory")
        # Release reserved inventory
        return {"inventory_released": True}

    async def compensate_payment(result):
        logger.info("compensating", step="payment")
        # Refund payment
        return {"payment_refunded": True}

    # Build graph
    builder.add_task_node("reserve", "Reserve Inventory", reserve_inventory)
    builder.add_task_node("charge", "Charge Payment", charge_payment)
    builder.add_task_node("ship", "Ship Order", ship_order)

    builder.connect("reserve", "charge")
    builder.connect("charge", "ship")

    builder.set_entry("reserve")
    builder.set_exit("ship")

    graph = builder.build()

    # Create workflow with compensation
    workflow = WorkflowDefinition(
        name="Order Processing Saga",
        pattern=WorkflowPattern.SAGA,
        graph=graph,
        compensation_handlers={
            "reserve": compensate_inventory,
            "charge": compensate_payment,
        },
    )

    engine.register_workflow(workflow)

    # Execute successful saga
    logger.info("executing_successful_saga")
    execution = await engine.execute_workflow(
        workflow_id=workflow.workflow_id,
        input_data={"order_id": "12345"},
    )

    logger.info("saga_result", success=execution.error is None)


async def example_workflow_coordinator():
    """Example of using workflow coordinator for multi-agent workflows."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="workflow_coordinator")

    coordinator = WorkflowCoordinator()

    # Create workflow with agent selection
    workflow = await coordinator.create_agent_workflow(
        name="Multi-Agent Analysis",
        steps=[
            {
                "id": "analyze",
                "name": "Analyze Data",
                "required_capabilities": [AgentCapability.REASONING],
            },
            {
                "id": "execute",
                "name": "Execute Plan",
                "required_capabilities": [AgentCapability.EXECUTION],
            },
            {
                "id": "communicate",
                "name": "Send Results",
                "required_capabilities": [AgentCapability.COMMUNICATION],
            },
        ],
        pattern=WorkflowPattern.SEQUENTIAL,
    )

    logger.info(
        "agent_workflow_created",
        workflow_id=workflow.workflow_id,
        name=workflow.name,
    )

    # Create map-reduce workflow
    map_reduce_workflow = await coordinator.create_map_reduce_workflow(
        name="Distributed Processing",
        map_capability=AgentCapability.EXECUTION,
        reduce_capability=AgentCapability.REASONING,
        num_mappers=3,
    )

    logger.info(
        "map_reduce_workflow_created",
        workflow_id=map_reduce_workflow.workflow_id,
    )

    # Create approval workflow
    approval_workflow = await coordinator.create_approval_workflow(
        name="Task with Approval",
        task_capability=AgentCapability.EXECUTION,
    )

    logger.info(
        "approval_workflow_created",
        workflow_id=approval_workflow.workflow_id,
    )


async def main():
    """Run all orchestration examples."""
    await example_sequential_workflow()
    print("\n" + "=" * 60 + "\n")

    await example_conditional_workflow()
    print("\n" + "=" * 60 + "\n")

    await example_parallel_workflow()
    print("\n" + "=" * 60 + "\n")

    await example_human_in_loop_workflow()
    print("\n" + "=" * 60 + "\n")

    await example_saga_workflow()
    print("\n" + "=" * 60 + "\n")

    await example_workflow_coordinator()


if __name__ == "__main__":
    asyncio.run(main())
