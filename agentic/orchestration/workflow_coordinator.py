"""
Workflow coordinator for managing multi-agent workflows.

Provides:
- Agent orchestration
- Task distribution
- Result aggregation
- Workflow monitoring
"""

from typing import Any, Dict, List, Optional
from uuid import UUID

from agentic.core.registry import get_registry
from agentic.core.types import AgentCapability
from agentic.observability.logger import AgenticLogger
from agentic.orchestration.workflow_engine import WorkflowDefinition, WorkflowEngine, WorkflowPattern
from agentic.orchestration.execution_graph import ExecutionGraphBuilder


class WorkflowCoordinator:
    """
    Coordinates workflows across multiple agents.

    Features:
    - Agent selection based on capabilities
    - Task distribution
    - Result aggregation
    - Monitoring and recovery
    """

    def __init__(self):
        self.logger = AgenticLogger(__name__)
        self.workflow_engine = WorkflowEngine()
        self.registry = get_registry()

    async def create_agent_workflow(
        self,
        name: str,
        steps: List[Dict[str, Any]],
        pattern: WorkflowPattern = WorkflowPattern.SEQUENTIAL,
    ) -> WorkflowDefinition:
        """
        Create a workflow with automatic agent selection.

        Args:
            name: Workflow name
            steps: List of steps with required capabilities
            pattern: Execution pattern

        Example:
            steps = [
                {
                    "id": "analyze",
                    "name": "Analyze Data",
                    "required_capabilities": [AgentCapability.REASONING],
                },
                {
                    "id": "execute",
                    "name": "Execute Task",
                    "required_capabilities": [AgentCapability.EXECUTION],
                }
            ]
        """
        builder = ExecutionGraphBuilder(name=name)

        # Create nodes for each step
        for i, step in enumerate(steps):
            step_id = step["id"]
            step_name = step["name"]
            required_caps = step.get("required_capabilities", [])

            # Find suitable agent
            agent = self._find_suitable_agent(required_caps)

            if agent:
                # Create handler that delegates to agent
                async def step_handler(state: Dict[str, Any], agent_id=agent.agent_id):
                    # In production, would send A2A message to agent
                    self.logger.info(
                        "delegating_to_agent",
                        step=step_id,
                        agent_id=agent_id,
                    )
                    return {"status": "completed", "agent_id": str(agent_id)}

                builder.add_agent_node(
                    node_id=step_id,
                    name=step_name,
                    agent_id=agent.agent_id,
                )
            else:
                # Create task node without specific agent
                async def step_handler(state: Dict[str, Any]):
                    self.logger.warning(
                        "no_agent_found",
                        step=step_id,
                        required_capabilities=required_caps,
                    )
                    return {"status": "no_agent"}

                builder.add_task_node(
                    node_id=step_id,
                    name=step_name,
                    handler=step_handler,
                )

            # Connect sequential steps
            if i > 0:
                prev_step = steps[i - 1]["id"]
                builder.connect(prev_step, step_id)

        # Set entry and exit points
        if steps:
            builder.set_entry(steps[0]["id"])
            builder.set_exit(steps[-1]["id"])

        # Build graph
        graph = builder.build()

        # Create workflow definition
        workflow = WorkflowDefinition(
            name=name,
            pattern=pattern,
            graph=graph,
        )

        # Register workflow
        self.workflow_engine.register_workflow(workflow)

        self.logger.info(
            "workflow_created",
            workflow_id=workflow.workflow_id,
            name=name,
            steps=len(steps),
        )

        return workflow

    async def execute_workflow(
        self,
        workflow_id: UUID,
        input_data: Dict[str, Any],
    ) -> Any:
        """Execute a workflow."""
        execution = await self.workflow_engine.execute_workflow(
            workflow_id=workflow_id,
            input_data=input_data,
        )

        return execution.result

    def _find_suitable_agent(
        self,
        required_capabilities: List[AgentCapability],
    ) -> Optional[Any]:
        """Find a suitable agent for the task."""
        if not required_capabilities:
            return None

        # Use registry to find best agent
        agent = self.registry.find_best_agent(
            required_capabilities=required_capabilities,
        )

        return agent

    async def create_map_reduce_workflow(
        self,
        name: str,
        map_capability: AgentCapability,
        reduce_capability: AgentCapability,
        num_mappers: int = 3,
    ) -> WorkflowDefinition:
        """
        Create a map-reduce workflow.

        Args:
            name: Workflow name
            map_capability: Capability for map phase
            reduce_capability: Capability for reduce phase
            num_mappers: Number of parallel mappers
        """
        builder = ExecutionGraphBuilder(name=name)

        # Add map nodes
        for i in range(num_mappers):
            async def map_handler(state: Dict[str, Any], mapper_id=i):
                self.logger.info("executing_mapper", mapper_id=mapper_id)
                return {"mapper": mapper_id, "result": f"mapped_{mapper_id}"}

            builder.add_task_node(
                node_id=f"map_{i}",
                name=f"Mapper {i}",
                handler=map_handler,
            )

        # Add merge node
        async def merge_handler(state: Dict[str, Any]):
            self.logger.info("merging_results")
            return {"merged": True}

        builder.add_task_node(
            node_id="merge",
            name="Merge",
            handler=merge_handler,
        )

        # Add reduce node
        async def reduce_handler(state: Dict[str, Any]):
            self.logger.info("reducing_results")
            return {"reduced": True}

        builder.add_task_node(
            node_id="reduce",
            name="Reduce",
            handler=reduce_handler,
        )

        # Connect all mappers to merge
        for i in range(num_mappers):
            builder.connect(f"map_{i}", "merge")

        # Connect merge to reduce
        builder.connect("merge", "reduce")

        # Set entry and exit
        builder.set_entry("map_0")
        builder.set_exit("reduce")

        # Build and register
        graph = builder.build()
        workflow = WorkflowDefinition(
            name=name,
            pattern=WorkflowPattern.PARALLEL,
            graph=graph,
        )

        self.workflow_engine.register_workflow(workflow)

        return workflow

    async def create_approval_workflow(
        self,
        name: str,
        task_capability: AgentCapability,
    ) -> WorkflowDefinition:
        """
        Create a workflow with human approval.

        Args:
            name: Workflow name
            task_capability: Capability for task execution
        """
        builder = ExecutionGraphBuilder(name=name)

        # Add task execution node
        async def task_handler(state: Dict[str, Any]):
            return {"task": "completed", "needs_approval": True}

        builder.add_task_node(
            node_id="execute_task",
            name="Execute Task",
            handler=task_handler,
        )

        # Add human approval node
        builder.add_human_node(
            node_id="human_approval",
            name="Human Approval",
            description="Review and approve task results",
        )

        # Add finalization node
        async def finalize_handler(state: Dict[str, Any]):
            return {"finalized": True}

        builder.add_task_node(
            node_id="finalize",
            name="Finalize",
            handler=finalize_handler,
        )

        # Connect nodes
        builder.connect("execute_task", "human_approval")
        builder.connect("human_approval", "finalize")

        # Set entry and exit
        builder.set_entry("execute_task")
        builder.set_exit("finalize")

        # Build and register
        graph = builder.build()
        workflow = WorkflowDefinition(
            name=name,
            pattern=WorkflowPattern.HUMAN_IN_LOOP,
            graph=graph,
        )

        self.workflow_engine.register_workflow(workflow)

        return workflow
