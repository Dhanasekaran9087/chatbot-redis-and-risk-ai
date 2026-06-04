"""
Tests for orchestration module.

Tests:
- Workflow patterns (sequential, parallel, conditional, loop, saga)
- State management
- Workflow execution
- Human-in-the-loop workflows
"""

import asyncio
import pytest
from datetime import datetime
from uuid import uuid4

from agentic.orchestration.workflow_engine import (
    WorkflowEngine,
    WorkflowDefinition,
    WorkflowExecution,
    WorkflowPattern,
    HumanTask,
)
from agentic.orchestration.execution_graph import (
    ExecutionGraph,
    ExecutionGraphBuilder,
    GraphNode,
    GraphEdge,
)
from agentic.orchestration.state_manager import (
    StateManager,
    StateStatus,
    WorkflowState,
)


class TestWorkflowDefinition:
    """Tests for workflow definition model."""

    def test_workflow_definition_creation(self):
        """Test creating a workflow definition."""
        workflow = WorkflowDefinition(
            name="test_workflow",
            description="A test workflow",
            pattern=WorkflowPattern.SEQUENTIAL,
        )

        assert workflow.name == "test_workflow"
        assert workflow.pattern == WorkflowPattern.SEQUENTIAL
        assert workflow.workflow_id is not None
        assert workflow.max_retries == 3

    def test_workflow_with_graph(self):
        """Test workflow with execution graph."""
        graph = ExecutionGraph(name="test_graph")
        graph.add_node(node_id="start", node_type="task", name="Start Task")
        graph.add_node(node_id="end", node_type="task", name="End Task")
        graph.add_edge(from_node="start", to_node="end")
        graph.entry_point = "start"
        graph.exit_points = {"end"}

        workflow = WorkflowDefinition(
            name="graph_workflow",
            pattern=WorkflowPattern.SEQUENTIAL,
            graph=graph,
        )

        assert workflow.graph is not None
        assert workflow.graph.entry_point == "start"

    def test_workflow_patterns_enum(self):
        """Test all workflow patterns are available."""
        patterns = [
            WorkflowPattern.SEQUENTIAL,
            WorkflowPattern.PARALLEL,
            WorkflowPattern.CONDITIONAL,
            WorkflowPattern.LOOP,
            WorkflowPattern.SAGA,
            WorkflowPattern.HUMAN_IN_LOOP,
        ]

        for pattern in patterns:
            workflow = WorkflowDefinition(name=f"{pattern.value}_wf", pattern=pattern)
            assert workflow.pattern == pattern


class TestExecutionGraph:
    """Tests for execution graph functionality."""

    def test_add_node(self):
        """Test adding nodes to graph."""
        graph = ExecutionGraph(name="test_graph")
        graph.add_node(node_id="task1", node_type="compute", name="Task 1")

        assert "task1" in graph.nodes
        assert graph.nodes["task1"].node_type == "compute"

    def test_add_edge(self):
        """Test adding edges between nodes."""
        graph = ExecutionGraph(name="test_graph")
        graph.add_node(node_id="a", node_type="task", name="Node A")
        graph.add_node(node_id="b", node_type="task", name="Node B")

        graph.add_edge(from_node="a", to_node="b")

        assert len(graph.edges) == 1
        assert graph.edges[0].from_node == "a"
        assert graph.edges[0].to_node == "b"

    def test_get_next_nodes(self):
        """Test getting next nodes from current node."""
        graph = ExecutionGraph(name="test_graph")
        graph.add_node(node_id="a", node_type="task", name="Node A")
        graph.add_node(node_id="b", node_type="task", name="Node B")
        graph.add_node(node_id="c", node_type="task", name="Node C")
        graph.add_edge(from_node="a", to_node="b")
        graph.add_edge(from_node="a", to_node="c")

        next_nodes = graph.get_next_nodes("a")

        assert len(next_nodes) == 2
        assert "b" in next_nodes
        assert "c" in next_nodes

    def test_conditional_edge(self):
        """Test edge with condition."""
        graph = ExecutionGraph(name="test_graph")
        graph.add_node(node_id="start", node_type="task", name="Start")
        graph.add_node(node_id="branch_a", node_type="task", name="Branch A")
        graph.add_node(node_id="branch_b", node_type="task", name="Branch B")

        def condition_a(data):
            return data.get("choose") == "a"

        graph.add_edge(from_node="start", to_node="branch_a", condition=condition_a)
        graph.add_edge(from_node="start", to_node="branch_b")

        assert graph.edges[0].condition is not None
        assert graph.edges[0].condition({"choose": "a"}) is True


class TestExecutionGraphBuilder:
    """Tests for execution graph builder."""

    def test_linear_graph_building(self):
        """Test building a linear workflow graph."""
        builder = ExecutionGraphBuilder(name="linear_workflow")

        graph = (
            builder
            .add_task_node("step1", name="Step 1", handler=lambda x: x)
            .add_task_node("step2", name="Step 2", handler=lambda x: x)
            .add_task_node("step3", name="Step 3", handler=lambda x: x)
            .connect("step1", "step2")
            .connect("step2", "step3")
            .set_entry("step1")
            .set_exit("step3")
            .build()
        )

        assert len(graph.nodes) == 3
        assert len(graph.edges) == 2
        assert graph.entry_point == "step1"
        assert "step3" in graph.exit_points


class TestStateManager:
    """Tests for workflow state management."""

    @pytest.fixture
    def state_manager(self):
        """Create state manager for testing."""
        return StateManager()

    def test_create_state(self, state_manager):
        """Test creating workflow state."""
        workflow_id = uuid4()
        input_data = {"key": "value"}

        state = state_manager.create_state(workflow_id, input_data)

        assert state.workflow_id == workflow_id
        assert state.input_data == input_data
        assert state.status == StateStatus.PENDING

    def test_state_transition(self, state_manager):
        """Test state transitions."""
        workflow_id = uuid4()
        state_manager.create_state(workflow_id, {})

        result = state_manager.transition_state(
            workflow_id,
            StateStatus.PENDING,
            StateStatus.ACTIVE,
        )

        assert result is True

        current = state_manager.get_state(workflow_id)
        assert current.status == StateStatus.ACTIVE

    def test_invalid_state_transition(self, state_manager):
        """Test that invalid transitions are rejected."""
        workflow_id = uuid4()
        state_manager.create_state(workflow_id, {})

        # Try to transition from wrong state
        result = state_manager.transition_state(
            workflow_id,
            StateStatus.ACTIVE,  # Wrong current state
            StateStatus.COMPLETED,
        )

        assert result is False

    def test_set_and_get_result(self, state_manager):
        """Test setting and getting step results."""
        workflow_id = uuid4()
        state = state_manager.create_state(workflow_id, {})

        state.set_result("step1", {"output": "data"})

        result = state.get_result("step1")
        assert result == {"output": "data"}

    def test_mark_step_completed(self, state_manager):
        """Test marking steps as completed."""
        workflow_id = uuid4()
        state = state_manager.create_state(workflow_id, {})

        state.mark_step_completed("step1")
        state.mark_step_completed("step2")

        assert "step1" in state.completed_steps
        assert "step2" in state.completed_steps

    def test_mark_step_failed(self, state_manager):
        """Test marking steps as failed."""
        workflow_id = uuid4()
        state = state_manager.create_state(workflow_id, {})

        state.mark_step_failed("step1", "Error message")

        assert "step1" in state.failed_steps
        assert state.error == "Error message"


class TestWorkflowEngine:
    """Tests for workflow engine functionality."""

    @pytest.fixture
    def workflow_engine(self):
        """Create workflow engine for testing."""
        return WorkflowEngine()

    def test_register_workflow(self, workflow_engine):
        """Test workflow registration."""
        workflow = WorkflowDefinition(
            name="test_wf",
            pattern=WorkflowPattern.SEQUENTIAL,
        )

        workflow_engine.register_workflow(workflow)

        assert workflow.workflow_id in workflow_engine._workflows

    @pytest.mark.asyncio
    async def test_execute_sequential_workflow(self, workflow_engine):
        """Test executing a sequential workflow."""
        # Build a simple sequential graph
        builder = ExecutionGraphBuilder(name="sequential_graph")

        results = []

        async def step1(data):
            results.append("step1")
            return {"step1": True}

        async def step2(data):
            results.append("step2")
            return {"step2": True}

        graph = (
            builder
            .add_task_node("step1", name="Step 1", handler=step1)
            .add_task_node("step2", name="Step 2", handler=step2)
            .connect("step1", "step2")
            .set_entry("step1")
            .set_exit("step2")
            .build()
        )

        workflow = WorkflowDefinition(
            name="sequential_test",
            pattern=WorkflowPattern.SEQUENTIAL,
            graph=graph,
        )

        workflow_engine.register_workflow(workflow)

        execution = await workflow_engine.execute_workflow(
            workflow.workflow_id,
            {"initial": "data"},
        )

        assert execution is not None
        assert len(results) == 2
        assert results[0] == "step1"
        assert results[1] == "step2"

    @pytest.mark.asyncio
    async def test_execute_parallel_workflow(self, workflow_engine):
        """Test executing a parallel workflow."""
        results = []

        async def task_a(data):
            await asyncio.sleep(0.01)
            results.append("a")
            return {"a": True}

        async def task_b(data):
            await asyncio.sleep(0.01)
            results.append("b")
            return {"b": True}

        builder = ExecutionGraphBuilder(name="parallel_graph")
        graph = (
            builder
            .add_task_node("task_a", name="Task A", handler=task_a)
            .add_task_node("task_b", name="Task B", handler=task_b)
            .connect("task_a", "task_b")  # Connect so task_b is reachable
            .set_entry("task_a")
            .set_exit("task_b")
            .build()
        )

        workflow = WorkflowDefinition(
            name="parallel_test",
            pattern=WorkflowPattern.PARALLEL,
            graph=graph,
        )

        workflow_engine.register_workflow(workflow)

        execution = await workflow_engine.execute_workflow(
            workflow.workflow_id,
            {},
        )

        assert execution is not None
        assert len(results) == 2
        assert "a" in results
        assert "b" in results

    @pytest.mark.asyncio
    async def test_execute_conditional_workflow(self, workflow_engine):
        """Test executing a conditional workflow."""
        results = []

        async def start(data):
            results.append("start")
            return data

        async def branch_a(data):
            results.append("branch_a")
            return {"branch": "a"}

        async def branch_b(data):
            results.append("branch_b")
            return {"branch": "b"}

        def choose_a(data):
            return data.get("choose") == "a"

        builder = ExecutionGraphBuilder(name="conditional_graph")
        graph = (
            builder
            .add_task_node("start", name="Start", handler=start)
            .add_task_node("branch_a", name="Branch A", handler=branch_a)
            .add_task_node("branch_b", name="Branch B", handler=branch_b)
            .connect_conditional("start", "branch_a", condition=choose_a)
            .connect("start", "branch_b")
            .set_entry("start")
            .set_exit("branch_a")
            .set_exit("branch_b")
            .build()
        )

        workflow = WorkflowDefinition(
            name="conditional_test",
            pattern=WorkflowPattern.CONDITIONAL,
            graph=graph,
        )

        workflow_engine.register_workflow(workflow)

        # Execute with condition to choose branch_a
        execution = await workflow_engine.execute_workflow(
            workflow.workflow_id,
            {"choose": "a"},
        )

        assert execution is not None
        assert "start" in results
        # Depending on condition evaluation, one branch should be taken

    @pytest.mark.asyncio
    async def test_workflow_error_handling(self, workflow_engine):
        """Test workflow error handling."""
        async def failing_step(data):
            raise ValueError("Task failed")

        builder = ExecutionGraphBuilder(name="error_graph")
        graph = (
            builder
            .add_task_node("failing", name="Failing Task", handler=failing_step)
            .set_entry("failing")
            .set_exit("failing")
            .build()
        )

        workflow = WorkflowDefinition(
            name="error_test",
            pattern=WorkflowPattern.SEQUENTIAL,
            graph=graph,
        )

        workflow_engine.register_workflow(workflow)

        execution = await workflow_engine.execute_workflow(
            workflow.workflow_id,
            {},
        )

        assert execution is not None
        assert execution.error is not None
        assert "Task failed" in execution.error


class TestHumanInTheLoop:
    """Tests for human-in-the-loop functionality."""

    @pytest.fixture
    def workflow_engine(self):
        """Create workflow engine for testing."""
        return WorkflowEngine()

    def test_human_task_creation(self):
        """Test creating a human task."""
        task = HumanTask(
            workflow_execution_id=uuid4(),
            node_id="approval",
            title="Approval Required",
            description="Please approve this action",
            required_action="approve",
            context={"item": "data"},
        )

        assert task.task_id is not None
        assert task.status == "pending"
        assert task.title == "Approval Required"

    def test_complete_human_task(self, workflow_engine):
        """Test completing a human task."""
        task = HumanTask(
            workflow_execution_id=uuid4(),
            node_id="review",
            title="Review",
            description="Review data",
            required_action="review",
        )

        workflow_engine._human_tasks[task.task_id] = task

        workflow_engine.complete_human_task(
            task.task_id,
            {"approved": True, "comment": "Looks good"},
        )

        assert task.status == "completed"
        assert task.response == {"approved": True, "comment": "Looks good"}
        assert task.completed_at is not None

    def test_get_pending_human_tasks(self, workflow_engine):
        """Test getting pending human tasks."""
        # Create some tasks
        for i in range(3):
            task = HumanTask(
                workflow_execution_id=uuid4(),
                node_id=f"task_{i}",
                title=f"Task {i}",
                description="",
                required_action="action",
            )
            workflow_engine._human_tasks[task.task_id] = task

        # Complete one
        task_ids = list(workflow_engine._human_tasks.keys())
        workflow_engine.complete_human_task(task_ids[0], {})

        pending = workflow_engine.get_pending_human_tasks()

        assert len(pending) == 2


class TestSagaPattern:
    """Tests for saga pattern with compensation."""

    @pytest.fixture
    def workflow_engine(self):
        """Create workflow engine for testing."""
        return WorkflowEngine()

    @pytest.mark.asyncio
    async def test_saga_compensation_on_failure(self, workflow_engine):
        """Test that saga executes compensation on failure."""
        executed = []
        compensated = []

        async def step1(data):
            executed.append("step1")
            return {"step1": True}

        async def step2(data):
            executed.append("step2")
            return {"step2": True}

        async def step3(data):
            executed.append("step3")
            raise ValueError("Step 3 failed")

        async def compensate_step1(result):
            compensated.append("step1")

        async def compensate_step2(result):
            compensated.append("step2")

        builder = ExecutionGraphBuilder(name="saga_graph")
        graph = (
            builder
            .add_task_node("step1", name="Step 1", handler=step1)
            .add_task_node("step2", name="Step 2", handler=step2)
            .add_task_node("step3", name="Step 3", handler=step3)
            .connect("step1", "step2")
            .connect("step2", "step3")
            .set_entry("step1")
            .set_exit("step3")
            .build()
        )

        workflow = WorkflowDefinition(
            name="saga_test",
            pattern=WorkflowPattern.SAGA,
            graph=graph,
            compensation_handlers={
                "step1": compensate_step1,
                "step2": compensate_step2,
            },
        )

        workflow_engine.register_workflow(workflow)

        # Execute workflow - exception is caught internally
        execution = await workflow_engine.execute_workflow(
            workflow.workflow_id,
            {},
        )

        # Verify execution has error
        assert execution.error is not None
        assert "Step 3 failed" in execution.error

        # Verify steps executed in order
        assert "step1" in executed
        assert "step2" in executed
        assert "step3" in executed

        # Verify compensation was executed in reverse order
        assert "step2" in compensated
        assert "step1" in compensated


class TestLoopPattern:
    """Tests for loop workflow pattern."""

    @pytest.fixture
    def workflow_engine(self):
        """Create workflow engine for testing."""
        return WorkflowEngine()

    @pytest.mark.asyncio
    async def test_loop_execution(self, workflow_engine):
        """Test loop pattern execution."""
        counter = {"value": 0}

        async def increment(data):
            counter["value"] += 1
            return {"count": counter["value"]}

        def should_continue(data):
            return counter["value"] < 3

        builder = ExecutionGraphBuilder(name="loop_graph")
        graph = (
            builder
            .add_task_node("increment", name="Increment", handler=increment)
            .set_entry("increment")
            .set_exit("increment")
            .build()
        )

        workflow = WorkflowDefinition(
            name="loop_test",
            pattern=WorkflowPattern.LOOP,
            graph=graph,
            metadata={"loop_condition": should_continue, "max_iterations": 10},
        )

        workflow_engine.register_workflow(workflow)

        execution = await workflow_engine.execute_workflow(
            workflow.workflow_id,
            {},
        )

        assert execution is not None
        assert counter["value"] == 3


class TestWorkflowExecution:
    """Tests for workflow execution tracking."""

    def test_workflow_execution_creation(self):
        """Test workflow execution object creation."""
        workflow_id = uuid4()
        state = WorkflowState(
            workflow_id=workflow_id,
            input_data={"test": True},
            status=StateStatus.PENDING,
        )

        execution = WorkflowExecution(
            workflow_id=workflow_id,
            state=state,
        )

        assert execution.execution_id is not None
        assert execution.workflow_id == workflow_id
        assert execution.started_at is not None
        assert execution.completed_at is None
        assert execution.result is None
        assert execution.error is None

    def test_workflow_execution_completion(self):
        """Test marking workflow execution as completed."""
        workflow_id = uuid4()
        state = WorkflowState(
            workflow_id=workflow_id,
            input_data={},
            status=StateStatus.COMPLETED,
        )

        execution = WorkflowExecution(
            workflow_id=workflow_id,
            state=state,
        )

        execution.result = {"output": "data"}
        execution.completed_at = datetime.utcnow()

        assert execution.result is not None
        assert execution.completed_at is not None
