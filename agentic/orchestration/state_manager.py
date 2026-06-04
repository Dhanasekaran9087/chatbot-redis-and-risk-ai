"""
Advanced state management for orchestration.

Provides:
- Hierarchical state machines
- State versioning and migration
- State validation
- State persistence
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class StateStatus(str, Enum):
    """State lifecycle status."""

    PENDING = "pending"
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PAUSED = "paused"


class StateTransition(BaseModel):
    """A state transition event."""

    transition_id: UUID = Field(default_factory=uuid4)
    from_state: str
    to_state: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    trigger: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class WorkflowState(BaseModel):
    """State for workflow execution."""

    workflow_id: UUID
    status: StateStatus = Field(default=StateStatus.PENDING)

    # Execution state
    current_step: Optional[str] = None
    completed_steps: Set[str] = Field(default_factory=set)
    failed_steps: Set[str] = Field(default_factory=set)

    # Data
    input_data: Dict[str, Any] = Field(default_factory=dict)
    output_data: Dict[str, Any] = Field(default_factory=dict)
    intermediate_results: Dict[str, Any] = Field(default_factory=dict)

    # Context
    context: Dict[str, Any] = Field(default_factory=dict)
    variables: Dict[str, Any] = Field(default_factory=dict)

    # Tracking
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None

    # History
    transitions: List[StateTransition] = Field(default_factory=list)

    # Versioning
    version: int = Field(default=1)

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            UUID: lambda v: str(v),
        }

    def add_transition(
        self,
        from_state: str,
        to_state: str,
        trigger: Optional[str] = None,
    ) -> None:
        """Add a state transition."""
        transition = StateTransition(
            from_state=from_state,
            to_state=to_state,
            trigger=trigger,
        )
        self.transitions.append(transition)

    def mark_step_completed(self, step: str) -> None:
        """Mark a step as completed."""
        self.completed_steps.add(step)
        if step in self.failed_steps:
            self.failed_steps.remove(step)

    def mark_step_failed(self, step: str, error: str) -> None:
        """Mark a step as failed."""
        self.failed_steps.add(step)
        self.error = error

    def is_step_completed(self, step: str) -> bool:
        """Check if a step is completed."""
        return step in self.completed_steps

    def get_result(self, step: str) -> Optional[Any]:
        """Get the result of a completed step."""
        return self.intermediate_results.get(step)

    def set_result(self, step: str, result: Any) -> None:
        """Set the result of a step."""
        self.intermediate_results[step] = result


class HierarchicalState(BaseModel):
    """Hierarchical state for nested workflows."""

    state_id: UUID = Field(default_factory=uuid4)
    name: str
    parent_state_id: Optional[UUID] = None
    children_state_ids: List[UUID] = Field(default_factory=list)

    # State data
    data: Dict[str, Any] = Field(default_factory=dict)
    status: StateStatus = Field(default=StateStatus.PENDING)

    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class StateManager:
    """
    Advanced state manager for workflows.

    Features:
    - Hierarchical state management
    - State versioning
    - State validation
    - State persistence
    """

    def __init__(self):
        self._states: Dict[UUID, WorkflowState] = {}
        self._hierarchical_states: Dict[UUID, HierarchicalState] = {}
        self._state_history: Dict[UUID, List[WorkflowState]] = {}

    def create_state(
        self,
        workflow_id: UUID,
        input_data: Optional[Dict[str, Any]] = None,
    ) -> WorkflowState:
        """Create a new workflow state."""
        state = WorkflowState(
            workflow_id=workflow_id,
            input_data=input_data or {},
            started_at=datetime.utcnow(),
        )

        self._states[workflow_id] = state
        self._state_history[workflow_id] = [state.model_copy(deep=True)]

        return state

    def get_state(self, workflow_id: UUID) -> Optional[WorkflowState]:
        """Get current state for a workflow."""
        return self._states.get(workflow_id)

    def update_state(
        self,
        workflow_id: UUID,
        updates: Dict[str, Any],
    ) -> Optional[WorkflowState]:
        """Update workflow state."""
        state = self._states.get(workflow_id)
        if not state:
            return None

        # Update fields
        for key, value in updates.items():
            if hasattr(state, key):
                setattr(state, key, value)

        # Increment version
        state.version += 1

        # Save to history
        self._state_history[workflow_id].append(state.model_copy(deep=True))

        return state

    def transition_state(
        self,
        workflow_id: UUID,
        from_status: StateStatus,
        to_status: StateStatus,
        trigger: Optional[str] = None,
    ) -> bool:
        """Transition state status."""
        state = self._states.get(workflow_id)
        if not state:
            return False

        if state.status != from_status:
            return False

        # Add transition
        state.add_transition(
            from_state=from_status.value,
            to_state=to_status.value,
            trigger=trigger,
        )

        # Update status
        state.status = to_status

        # Update completion time if completed or failed
        if to_status in [StateStatus.COMPLETED, StateStatus.FAILED, StateStatus.CANCELLED]:
            state.completed_at = datetime.utcnow()

        return True

    def get_state_history(
        self,
        workflow_id: UUID,
        limit: Optional[int] = None,
    ) -> List[WorkflowState]:
        """Get state history for a workflow."""
        history = self._state_history.get(workflow_id, [])
        if limit:
            return history[-limit:]
        return history

    def rollback_state(
        self,
        workflow_id: UUID,
        version: int,
    ) -> Optional[WorkflowState]:
        """Rollback state to a specific version."""
        history = self._state_history.get(workflow_id, [])

        for historical_state in reversed(history):
            if historical_state.version == version:
                # Restore this version
                self._states[workflow_id] = historical_state.model_copy(deep=True)
                return self._states[workflow_id]

        return None

    def create_hierarchical_state(
        self,
        name: str,
        parent_state_id: Optional[UUID] = None,
        data: Optional[Dict[str, Any]] = None,
    ) -> HierarchicalState:
        """Create a hierarchical state."""
        state = HierarchicalState(
            name=name,
            parent_state_id=parent_state_id,
            data=data or {},
        )

        self._hierarchical_states[state.state_id] = state

        # Link to parent
        if parent_state_id and parent_state_id in self._hierarchical_states:
            parent = self._hierarchical_states[parent_state_id]
            parent.children_state_ids.append(state.state_id)

        return state

    def get_hierarchical_state(
        self,
        state_id: UUID,
    ) -> Optional[HierarchicalState]:
        """Get a hierarchical state."""
        return self._hierarchical_states.get(state_id)

    def get_child_states(
        self,
        parent_state_id: UUID,
    ) -> List[HierarchicalState]:
        """Get all child states."""
        parent = self._hierarchical_states.get(parent_state_id)
        if not parent:
            return []

        return [
            self._hierarchical_states[child_id]
            for child_id in parent.children_state_ids
            if child_id in self._hierarchical_states
        ]

    def validate_state(
        self,
        state: WorkflowState,
        schema: Optional[Dict[str, Any]] = None,
    ) -> tuple[bool, Optional[str]]:
        """Validate a state against a schema."""
        if not schema:
            return True, None

        # Basic validation - in production, use jsonschema
        required_fields = schema.get("required", [])

        for field in required_fields:
            if field not in state.variables:
                return False, f"Missing required field: {field}"

        return True, None
