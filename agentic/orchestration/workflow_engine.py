"""
Workflow engine with advanced LangGraph patterns.

Provides:
- Workflow definition and execution
- Conditional branching
- Loops and iterations
- Human-in-the-loop workflows
- Saga pattern for distributed transactions
- Parallel execution
"""

import asyncio
import inspect
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from agentic.observability.logger import AgenticLogger
from agentic.orchestration.execution_graph import ExecutionGraph, ExecutionGraphBuilder
from agentic.orchestration.state_manager import StateManager, StateStatus, WorkflowState


async def _call_maybe_async(func: Callable, *args, **kwargs) -> Any:
    """Call a function that may be sync or async."""
    if asyncio.iscoroutinefunction(func):
        return await func(*args, **kwargs)
    else:
        result = func(*args, **kwargs)
        # Handle case where a non-async function returns a coroutine
        if inspect.iscoroutine(result):
            return await result
        return result


class WorkflowPattern(str, Enum):
    """Workflow execution patterns."""

    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"
    CONDITIONAL = "conditional"
    LOOP = "loop"
    SAGA = "saga"
    HUMAN_IN_LOOP = "human_in_loop"


class WorkflowDefinition(BaseModel):
    """Definition of a workflow."""

    workflow_id: UUID = Field(default_factory=uuid4)
    name: str
    description: Optional[str] = None
    pattern: WorkflowPattern

    # Execution graph
    graph: Optional[ExecutionGraph] = None

    # Configuration
    max_retries: int = Field(default=3)
    timeout_seconds: Optional[int] = None

    # Compensation (for saga pattern)
    compensation_handlers: Dict[str, Callable] = Field(default_factory=dict)

    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        arbitrary_types_allowed = True


class WorkflowExecution(BaseModel):
    """A workflow execution instance."""

    execution_id: UUID = Field(default_factory=uuid4)
    workflow_id: UUID
    state: WorkflowState

    # Timing
    started_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None

    # Results
    result: Optional[Any] = None
    error: Optional[str] = None


class HumanTask(BaseModel):
    """A task requiring human intervention."""

    task_id: UUID = Field(default_factory=uuid4)
    workflow_execution_id: UUID
    node_id: str

    # Task details
    title: str
    description: str
    required_action: str

    # Data
    context: Dict[str, Any] = Field(default_factory=dict)

    # Status
    status: str = Field(default="pending")
    assigned_to: Optional[str] = None

    # Timing
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None

    # Response
    response: Optional[Dict[str, Any]] = None


class WorkflowEngine:
    """
    Workflow engine for executing complex workflows.

    Features:
    - Multiple execution patterns
    - Conditional branching
    - Loops and iterations
    - Human-in-the-loop
    - Saga pattern
    - Parallel execution
    """

    def __init__(self):
        self.logger = AgenticLogger(__name__)
        self.state_manager = StateManager()

        # Workflow registry
        self._workflows: Dict[UUID, WorkflowDefinition] = {}
        self._executions: Dict[UUID, WorkflowExecution] = {}

        # Human tasks
        self._human_tasks: Dict[UUID, HumanTask] = {}

    def register_workflow(
        self,
        workflow: WorkflowDefinition,
    ) -> None:
        """Register a workflow definition."""
        self._workflows[workflow.workflow_id] = workflow
        self.logger.info(
            "workflow_registered",
            workflow_id=workflow.workflow_id,
            name=workflow.name,
        )

    async def execute_workflow(
        self,
        workflow_id: UUID,
        input_data: Dict[str, Any],
    ) -> WorkflowExecution:
        """Execute a workflow."""
        workflow = self._workflows.get(workflow_id)
        if not workflow:
            raise ValueError(f"Workflow {workflow_id} not found")

        # Create execution
        state = self.state_manager.create_state(workflow_id, input_data)
        execution = WorkflowExecution(
            workflow_id=workflow_id,
            state=state,
        )

        self._executions[execution.execution_id] = execution

        # Transition to ACTIVE status
        self.state_manager.transition_state(
            workflow_id,
            StateStatus.PENDING,
            StateStatus.ACTIVE,
        )

        self.logger.info(
            "workflow_execution_started",
            execution_id=execution.execution_id,
            workflow_id=workflow_id,
        )

        try:
            # Execute based on pattern
            if workflow.pattern == WorkflowPattern.SEQUENTIAL:
                result = await self._execute_sequential(workflow, state)
            elif workflow.pattern == WorkflowPattern.PARALLEL:
                result = await self._execute_parallel(workflow, state)
            elif workflow.pattern == WorkflowPattern.CONDITIONAL:
                result = await self._execute_conditional(workflow, state)
            elif workflow.pattern == WorkflowPattern.LOOP:
                result = await self._execute_loop(workflow, state)
            elif workflow.pattern == WorkflowPattern.SAGA:
                result = await self._execute_saga(workflow, state)
            elif workflow.pattern == WorkflowPattern.HUMAN_IN_LOOP:
                result = await self._execute_human_in_loop(workflow, state)
            else:
                raise ValueError(f"Unknown pattern: {workflow.pattern}")

            # Mark completed
            execution.result = result
            execution.completed_at = datetime.utcnow()
            self.state_manager.transition_state(
                workflow_id,
                StateStatus.ACTIVE,
                StateStatus.COMPLETED,
            )

            self.logger.info(
                "workflow_execution_completed",
                execution_id=execution.execution_id,
            )

        except Exception as e:
            execution.error = str(e)
            execution.completed_at = datetime.utcnow()
            self.state_manager.transition_state(
                workflow_id,
                StateStatus.ACTIVE,
                StateStatus.FAILED,
            )

            self.logger.error(
                "workflow_execution_failed",
                execution_id=execution.execution_id,
                error=str(e),
            )

        return execution

    async def _execute_sequential(
        self,
        workflow: WorkflowDefinition,
        state: WorkflowState,
    ) -> Any:
        """Execute workflow sequentially."""
        if not workflow.graph:
            raise ValueError("No execution graph defined")

        # Use compiled LangGraph
        if workflow.graph.compiled_graph:
            result = await workflow.graph.compiled_graph.ainvoke(state.input_data)
            return result

        # Manual execution
        current_node = workflow.graph.entry_point
        while current_node:
            node = workflow.graph.nodes.get(current_node)
            if not node or not node.handler:
                break

            # Execute node
            result = await node.handler(state.input_data)
            state.set_result(current_node, result)
            state.mark_step_completed(current_node)

            # Stop if this is an exit point
            if current_node in workflow.graph.exit_points:
                break

            # Get next node
            next_nodes = workflow.graph.get_next_nodes(current_node)
            current_node = next_nodes[0] if next_nodes else None

        return state.output_data

    async def _execute_parallel(
        self,
        workflow: WorkflowDefinition,
        state: WorkflowState,
    ) -> Any:
        """Execute workflow in parallel."""
        if not workflow.graph:
            raise ValueError("No execution graph defined")

        # Get all nodes to execute in parallel (nodes with parallel type, or all nodes with handlers)
        parallel_nodes = [
            node
            for node in workflow.graph.nodes.values()
            if node.node_type == "parallel" or (node.node_type == "task" and node.handler)
        ]

        # If no explicit parallel nodes, use all reachable nodes with handlers
        if not parallel_nodes:
            parallel_nodes = [
                node
                for node in workflow.graph.nodes.values()
                if node.handler
            ]

        # Execute all in parallel
        tasks = []
        node_order = []
        for node in parallel_nodes:
            if node.handler:
                task = node.handler(state.input_data)
                tasks.append(task)
                node_order.append(node)

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Collect results
        for i, node in enumerate(node_order):
            if isinstance(results[i], Exception):
                state.mark_step_failed(node.node_id, str(results[i]))
            else:
                state.set_result(node.node_id, results[i])
                state.mark_step_completed(node.node_id)

        return state.output_data

    async def _execute_conditional(
        self,
        workflow: WorkflowDefinition,
        state: WorkflowState,
    ) -> Any:
        """Execute workflow with conditional branching."""
        if not workflow.graph:
            raise ValueError("No execution graph defined")

        current_node = workflow.graph.entry_point

        while current_node and current_node not in workflow.graph.exit_points:
            node = workflow.graph.nodes.get(current_node)
            if not node:
                break

            # Execute node
            if node.handler:
                result = await node.handler(state.input_data)
                state.set_result(current_node, result)
                state.mark_step_completed(current_node)

            # Find conditional edge
            next_node = None
            for edge in workflow.graph.edges:
                if edge.from_node == current_node:
                    if edge.condition:
                        # Evaluate condition (handle both sync and async conditions)
                        should_take = await _call_maybe_async(edge.condition, state.input_data)
                        if should_take:
                            next_node = edge.to_node
                            break
                    else:
                        next_node = edge.to_node

            current_node = next_node

        return state.output_data

    async def _execute_loop(
        self,
        workflow: WorkflowDefinition,
        state: WorkflowState,
    ) -> Any:
        """Execute workflow with loops."""
        if not workflow.graph:
            raise ValueError("No execution graph defined")

        max_iterations = workflow.metadata.get("max_iterations", 10)
        iteration = 0

        while iteration < max_iterations:
            # Execute workflow body
            current_node = workflow.graph.entry_point

            while current_node:
                node = workflow.graph.nodes.get(current_node)
                if not node or not node.handler:
                    break

                result = await node.handler(state.input_data)
                state.set_result(f"{current_node}_{iteration}", result)

                # Check loop condition (handle both sync and async conditions)
                loop_condition = workflow.metadata.get("loop_condition")
                if loop_condition:
                    should_continue = await _call_maybe_async(loop_condition, state.input_data)
                    if not should_continue:
                        return state.output_data

                next_nodes = workflow.graph.get_next_nodes(current_node)
                current_node = next_nodes[0] if next_nodes else None

            iteration += 1

        return state.output_data

    async def _execute_saga(
        self,
        workflow: WorkflowDefinition,
        state: WorkflowState,
    ) -> Any:
        """Execute saga pattern for distributed transactions."""
        if not workflow.graph:
            raise ValueError("No execution graph defined")

        completed_steps = []

        try:
            # Execute each step
            current_node = workflow.graph.entry_point

            while current_node:
                node = workflow.graph.nodes.get(current_node)
                if not node or not node.handler:
                    break

                # Execute step
                result = await node.handler(state.input_data)
                state.set_result(current_node, result)
                state.mark_step_completed(current_node)
                completed_steps.append(current_node)

                # Stop if this is an exit point
                if current_node in workflow.graph.exit_points:
                    break

                next_nodes = workflow.graph.get_next_nodes(current_node)
                current_node = next_nodes[0] if next_nodes else None

            return state.output_data

        except Exception as e:
            # Compensate in reverse order
            self.logger.warning(
                "saga_failure_compensating",
                execution_id=state.workflow_id,
                error=str(e),
            )

            for step in reversed(completed_steps):
                compensation = workflow.compensation_handlers.get(step)
                if compensation:
                    try:
                        await compensation(state.get_result(step))
                        self.logger.info(
                            "compensation_completed",
                            step=step,
                        )
                    except Exception as comp_error:
                        self.logger.error(
                            "compensation_failed",
                            step=step,
                            error=str(comp_error),
                        )

            raise e

    async def _execute_human_in_loop(
        self,
        workflow: WorkflowDefinition,
        state: WorkflowState,
    ) -> Any:
        """Execute workflow with human-in-the-loop."""
        if not workflow.graph:
            raise ValueError("No execution graph defined")

        current_node = workflow.graph.entry_point

        while current_node and current_node not in workflow.graph.exit_points:
            node = workflow.graph.nodes.get(current_node)
            if not node:
                break

            # Check if human intervention required
            if node.node_type == "human":
                # Create human task
                task = await self._create_human_task(
                    workflow_id=state.workflow_id,
                    node_id=current_node,
                    context=state.input_data,
                )

                # Wait for human response
                response = await self._wait_for_human_response(task.task_id)
                state.set_result(current_node, response)

            elif node.handler:
                # Regular execution
                result = await node.handler(state.input_data)
                state.set_result(current_node, result)

            state.mark_step_completed(current_node)
            next_nodes = workflow.graph.get_next_nodes(current_node)
            current_node = next_nodes[0] if next_nodes else None

        return state.output_data

    async def _create_human_task(
        self,
        workflow_id: UUID,
        node_id: str,
        context: Dict[str, Any],
    ) -> HumanTask:
        """Create a human task."""
        task = HumanTask(
            workflow_execution_id=workflow_id,
            node_id=node_id,
            title=f"Action required for {node_id}",
            description="Human intervention required",
            required_action="review_and_approve",
            context=context,
        )

        self._human_tasks[task.task_id] = task

        self.logger.info(
            "human_task_created",
            task_id=task.task_id,
            workflow_id=workflow_id,
        )

        return task

    async def _wait_for_human_response(
        self,
        task_id: UUID,
        timeout_seconds: int = 3600,
    ) -> Dict[str, Any]:
        """Wait for human response (with timeout)."""
        # In production, this would use a proper queuing system
        # For now, simulate waiting
        await asyncio.sleep(1)

        task = self._human_tasks.get(task_id)
        if task and task.response:
            return task.response

        # Timeout or no response
        return {"status": "timeout", "message": "No human response received"}

    def complete_human_task(
        self,
        task_id: UUID,
        response: Dict[str, Any],
    ) -> None:
        """Complete a human task with a response."""
        task = self._human_tasks.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")

        task.response = response
        task.status = "completed"
        task.completed_at = datetime.utcnow()

        self.logger.info(
            "human_task_completed",
            task_id=task_id,
        )

    def get_pending_human_tasks(self) -> List[HumanTask]:
        """Get all pending human tasks."""
        return [
            task
            for task in self._human_tasks.values()
            if task.status == "pending"
        ]
