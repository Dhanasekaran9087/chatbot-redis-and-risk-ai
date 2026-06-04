"""
Base agent class with LangGraph state management.
All agents in the framework inherit from this class.
"""

import asyncio
import traceback
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING
from uuid import UUID, uuid4

from langgraph.graph import StateGraph
from pydantic import BaseModel

from config.settings import get_settings
from agentic.core.types import (
    AgentCapability,
    AgentMetadata,
    AgentState,
    AgentStatus,
    HealthStatus,
    SecurityContext,
    TaskResult,
)

if TYPE_CHECKING:
    from agentic.core.lifecycle_manager import AgentLifecycleManager, CascadePolicy, SpawnPermission
    from agentic.core.agent_factory import AgentFactory, AgentSpecification


class AgentConfig(BaseModel):
    """Configuration for agent initialization."""

    name: str
    description: str
    agent_type: str
    capabilities: List[AgentCapability] = []
    parent_id: Optional[UUID] = None
    security_context: Optional[SecurityContext] = None
    config: Dict[str, Any] = {}


class BaseAgent(ABC):
    """
    Abstract base class for all agents in the framework.

    Provides core functionality:
    - LangGraph-based state management
    - Lifecycle management with hooks
    - Message handling (A2A protocol)
    - Checkpointing and recovery
    - Telemetry and tracing
    - Child agent spawning
    """

    def __init__(self, config: AgentConfig):
        """Initialize the base agent."""
        self.settings = get_settings()
        self.config = config

        # Core identifiers
        self.agent_id = uuid4()
        self.metadata = AgentMetadata(
            agent_id=self.agent_id,
            name=config.name,
            description=config.description,
            agent_type=config.agent_type,
            capabilities=config.capabilities,
            parent_id=config.parent_id,
        )

        # State management
        self.state = AgentState(agent_id=self.agent_id)
        self._state_graph: Optional[StateGraph] = None

        # Security
        self.security_context = config.security_context or SecurityContext()

        # Lifecycle hooks
        self._hooks: Dict[str, List[Callable]] = {
            "on_create": [],
            "on_initialize": [],
            "on_message": [],
            "on_task_start": [],
            "on_task_complete": [],
            "on_error": [],
            "on_terminate": [],
        }

        # Child agents
        self._children: Dict[UUID, "BaseAgent"] = {}

        # Health monitoring
        self._start_time = datetime.utcnow()
        self._last_heartbeat = datetime.utcnow()
        self._error_count = 0
        self._active_tasks = 0

        # Shutdown flag
        self._shutdown = False

        # Call creation hook
        self._run_hooks("on_create")

    async def initialize(self) -> None:
        """
        Initialize the agent.
        Sets up state graph and prepares agent for operation.
        """
        try:
            self.state.status = AgentStatus.INITIALIZING

            # Build state graph
            self._state_graph = await self._build_state_graph()

            # Run initialization hooks
            await self._run_hooks_async("on_initialize")

            # Mark as ready (initialized and ready to accept tasks)
            self.state.status = AgentStatus.READY

        except Exception as e:
            self.state.status = AgentStatus.ERROR
            self.state.error = str(e)
            await self._handle_error(e)
            raise

    @abstractmethod
    async def _build_state_graph(self) -> StateGraph:
        """
        Build the LangGraph state graph for this agent.
        Must be implemented by subclasses.
        """
        pass

    @abstractmethod
    async def process(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process input and return output.
        Main processing logic - must be implemented by subclasses.
        """
        pass

    async def execute_task(
        self, task_id: str, task_data: Dict[str, Any]
    ) -> TaskResult:
        """
        Execute a task with full lifecycle management.
        """
        start_time = datetime.utcnow()
        self._active_tasks += 1

        try:
            # Update state
            self.state.status = AgentStatus.BUSY
            self.state.current_task = task_id

            # Run task start hooks
            await self._run_hooks_async("on_task_start", task_id=task_id, data=task_data)

            # Execute the task
            result = await self.process(task_data)

            # Calculate execution time
            execution_time = (datetime.utcnow() - start_time).total_seconds() * 1000

            # Create success result
            task_result = TaskResult(
                task_id=task_id,
                agent_id=self.agent_id,
                success=True,
                result=result,
                execution_time_ms=execution_time,
            )

            # Run task complete hooks
            await self._run_hooks_async("on_task_complete", result=task_result)

            return task_result

        except Exception as e:
            execution_time = (datetime.utcnow() - start_time).total_seconds() * 1000

            # Handle error
            await self._handle_error(e)

            # Create error result
            task_result = TaskResult(
                task_id=task_id,
                agent_id=self.agent_id,
                success=False,
                error=str(e),
                execution_time_ms=execution_time,
            )

            return task_result

        finally:
            self._active_tasks -= 1
            if self._active_tasks == 0:
                self.state.status = AgentStatus.IDLE
            self.state.current_task = None

    async def receive_message(self, message: Dict[str, Any]) -> None:
        """
        Receive and handle an A2A protocol message.
        """
        try:
            # Run message hooks
            await self._run_hooks_async("on_message", message=message)

            # Handle the message (to be implemented by subclasses)
            await self._handle_message(message)

        except Exception as e:
            await self._handle_error(e)

    async def send_message(
        self, recipient_id: UUID, message: Dict[str, Any]
    ) -> None:
        """
        Send a message to another agent via A2A protocol.
        """
        # This will be implemented with the A2A protocol module
        pass

    async def checkpoint(self) -> str:
        """
        Create a checkpoint of the current agent state.
        Returns checkpoint ID.
        """
        checkpoint_id = f"checkpoint_{self.agent_id}_{datetime.utcnow().isoformat()}"

        # Capture complete state
        checkpoint_data = {
            "checkpoint_id": checkpoint_id,
            "agent_id": str(self.agent_id),
            "metadata": self.metadata.model_dump(),
            "state": self.state.model_dump(),
            "config": self.config.model_dump(),
            "timestamp": datetime.utcnow().isoformat(),
        }

        # Store checkpoint (to be implemented with checkpoint manager)
        # For now, just update state
        self.state.checkpoint_id = checkpoint_id

        return checkpoint_id

    async def restore(self, checkpoint_id: str) -> None:
        """
        Restore agent state from a checkpoint.
        """
        # This will be implemented with the checkpoint manager
        pass

    def get_snapshot(self) -> Dict[str, Any]:
        """
        Get a snapshot of the current agent state.
        """
        return {
            "agent_id": str(self.agent_id),
            "metadata": self.metadata.model_dump(),
            "state": self.state.model_dump(),
            "health": self.get_health().model_dump(),
            "children": [str(child_id) for child_id in self._children.keys()],
        }

    async def spawn_child(
        self,
        agent_type: str,
        name: Optional[str] = None,
        capabilities: Optional[List[AgentCapability]] = None,
        config: Optional[Dict[str, Any]] = None,
        ttl_seconds: Optional[int] = None,
        **kwargs
    ) -> "BaseAgent":
        """
        Spawn a single child agent.

        Args:
            agent_type: Type of agent to create
            name: Optional agent name
            capabilities: Optional capabilities
            config: Optional configuration
            ttl_seconds: Optional time-to-live in seconds
            **kwargs: Additional arguments for agent factory

        Returns:
            Created child agent

        Raises:
            Exception: If spawning fails
        """
        from agentic.core.agent_factory import AgentSpecification, get_agent_factory
        from agentic.core.lifecycle_manager import get_lifecycle_manager

        factory = get_agent_factory()

        # Build specification
        spec = AgentSpecification(
            agent_type=agent_type,
            name=name or f"{agent_type}_child_{uuid4().hex[:8]}",
            capabilities=capabilities or [],
            config=config or {},
            parent_id=self.agent_id,
            ttl_seconds=ttl_seconds,
        )

        # Create child
        child = await factory.create_from_specification(spec)

        # Track child
        if hasattr(child, 'agent_id'):
            self._children[child.agent_id] = child

        return child

    async def spawn_swarm(
        self,
        agent_type: str,
        count: int,
        name_prefix: Optional[str] = None,
        capabilities: Optional[List[AgentCapability]] = None,
        configs: Optional[List[Dict[str, Any]]] = None,
        ttl_seconds: Optional[int] = None,
    ) -> List["BaseAgent"]:
        """
        Spawn multiple child agents for parallel work.

        Args:
            agent_type: Type of agent to create
            count: Number of agents to spawn
            name_prefix: Optional name prefix for agents
            capabilities: Optional capabilities for all agents
            configs: Optional list of individual configs
            ttl_seconds: Optional time-to-live in seconds

        Returns:
            List of created child agents
        """
        from agentic.core.agent_factory import AgentSpecification, get_agent_factory
        from agentic.core.lifecycle_manager import SpawnPermission, get_lifecycle_manager

        factory = get_agent_factory()
        lifecycle_manager = get_lifecycle_manager()

        # Check spawn permission
        allowed, reason = await lifecycle_manager.check_spawn_permission(
            self.agent_id, count=count
        )

        if not allowed:
            raise Exception(f"Cannot spawn swarm: {reason}")

        # Create agents
        children = []

        for i in range(count):
            config = configs[i] if configs and i < len(configs) else {}

            spec = AgentSpecification(
                agent_type=agent_type,
                name=f"{name_prefix or agent_type}_swarm_{i}",
                capabilities=capabilities or [],
                config=config,
                parent_id=self.agent_id,
                ttl_seconds=ttl_seconds,
            )

            try:
                child = await factory.create_from_specification(spec)

                # Register child with lifecycle manager
                if hasattr(child, 'agent_id'):
                    await lifecycle_manager.register_agent(
                        agent_id=child.agent_id,
                        agent_type=agent_type,
                        parent_id=self.agent_id,
                        spawn_permission=SpawnPermission.UNLIMITED,  # Allow spawned agents to spawn
                        ttl_seconds=ttl_seconds,
                    )

                    # Track child
                    self._children[child.agent_id] = child

                    children.append(child)

            except Exception as e:
                # Log error but continue creating other agents
                print(f"Failed to create swarm agent {i}: {e}")

        return children

    async def terminate_child(self, child_id: UUID) -> bool:
        """
        Terminate a specific child agent.

        Args:
            child_id: ID of child to terminate

        Returns:
            True if terminated, False if child not found
        """
        from agentic.core.lifecycle_manager import get_lifecycle_manager

        lifecycle_manager = get_lifecycle_manager()

        # Check if child exists
        if child_id not in self._children:
            return False

        try:
            # Unregister from lifecycle manager
            await lifecycle_manager.unregister_agent(child_id, cascade=True)

            # Remove from tracking
            child = self._children.pop(child_id, None)

            # Terminate child agent if it has terminate method
            if child and hasattr(child, 'terminate'):
                await child.terminate()

            return True

        except Exception as e:
            print(f"Failed to terminate child {child_id}: {e}")
            return False

    async def terminate_all_children(self, cascade: bool = True) -> int:
        """
        Terminate all child agents.

        Args:
            cascade: Whether to cascade to grandchildren

        Returns:
            Number of children terminated
        """
        from agentic.core.lifecycle_manager import get_lifecycle_manager

        lifecycle_manager = get_lifecycle_manager()
        terminated_count = 0

        # Get copy of child IDs to avoid modification during iteration
        child_ids = list(self._children.keys())

        for child_id in child_ids:
            try:
                # Unregister from lifecycle manager
                terminated_ids = await lifecycle_manager.unregister_agent(
                    child_id, cascade=cascade
                )
                terminated_count += len(terminated_ids)

                # Remove from tracking
                child = self._children.pop(child_id, None)

                # Terminate child agent
                if child and hasattr(child, 'terminate'):
                    await child.terminate()

            except Exception as e:
                print(f"Failed to terminate child {child_id}: {e}")

        return terminated_count

    async def adopt_agent(self, agent_id: UUID) -> bool:
        """
        Take ownership of an orphaned agent.

        Args:
            agent_id: ID of agent to adopt

        Returns:
            True if adopted successfully, False otherwise
        """
        from agentic.core.lifecycle_manager import get_lifecycle_manager

        lifecycle_manager = get_lifecycle_manager()

        # Get agent info
        agent_info = lifecycle_manager.get_agent_info(agent_id)

        if not agent_info:
            return False

        # Check if agent is orphaned or has different parent
        if agent_info.parent_id == self.agent_id:
            return True  # Already our child

        try:
            # Re-parent the agent
            await lifecycle_manager._reparent_agent(agent_id, self.agent_id)

            # TODO: Get actual agent instance if needed
            # For now, just track the ID
            # self._children[agent_id] = agent_instance

            return True

        except Exception as e:
            print(f"Failed to adopt agent {agent_id}: {e}")
            return False

    def get_health(self) -> HealthStatus:
        """
        Get current health status of the agent.
        """
        uptime = (datetime.utcnow() - self._start_time).total_seconds()

        return HealthStatus(
            agent_id=self.agent_id,
            is_healthy=self.state.status not in [AgentStatus.ERROR, AgentStatus.TERMINATED],
            status=self.state.status,
            last_heartbeat=self._last_heartbeat,
            uptime_seconds=uptime,
            active_tasks=self._active_tasks,
            error_count=self._error_count,
        )

    async def heartbeat(self) -> None:
        """
        Send heartbeat signal.
        """
        self._last_heartbeat = datetime.utcnow()

    async def terminate(self) -> None:
        """
        Gracefully terminate the agent.
        """
        try:
            self.state.status = AgentStatus.TERMINATING

            # Run termination hooks
            await self._run_hooks_async("on_terminate")

            # Terminate child agents
            for child in self._children.values():
                await child.terminate()

            # Set shutdown flag
            self._shutdown = True
            self.state.status = AgentStatus.TERMINATED

        except Exception as e:
            await self._handle_error(e)

    # Hook management
    def register_hook(self, event: str, callback: Callable) -> None:
        """Register a lifecycle hook."""
        if event in self._hooks:
            self._hooks[event].append(callback)

    def _run_hooks(self, event: str, **kwargs: Any) -> None:
        """Run synchronous hooks."""
        if event in self._hooks:
            for hook in self._hooks[event]:
                try:
                    hook(self, **kwargs)
                except Exception as e:
                    print(f"Hook {event} failed: {e}")

    async def _run_hooks_async(self, event: str, **kwargs: Any) -> None:
        """Run asynchronous hooks."""
        if event in self._hooks:
            for hook in self._hooks[event]:
                try:
                    if asyncio.iscoroutinefunction(hook):
                        await hook(self, **kwargs)
                    else:
                        hook(self, **kwargs)
                except Exception as e:
                    print(f"Hook {event} failed: {e}")

    async def _handle_error(self, error: Exception) -> None:
        """Handle errors with hooks and logging."""
        self._error_count += 1
        self.state.error = str(error)

        # Extract traceback
        tb = traceback.format_exc()

        # Run error hooks
        await self._run_hooks_async("on_error", error=error, traceback=tb)

    async def _handle_message(self, message: Dict[str, Any]) -> None:
        """
        Handle incoming message.
        Can be overridden by subclasses for custom message handling.
        """
        pass

    def __repr__(self) -> str:
        return (
            f"<{self.__class__.__name__} "
            f"id={self.agent_id} "
            f"name={self.metadata.name} "
            f"status={self.state.status}>"
        )
