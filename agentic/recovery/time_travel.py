"""
Time-Travel Debugging System.

Provides:
- Complete execution history storage
- State snapshots at decision points
- Replay capability from any checkpoint
- Execution comparison
- "What-if" analysis with branching
"""

import json
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ExecutionEventType(str, Enum):
    """Types of execution events."""

    AGENT_CREATED = "agent_created"
    AGENT_INITIALIZED = "agent_initialized"
    TASK_STARTED = "task_started"
    TASK_COMPLETED = "task_completed"
    MESSAGE_SENT = "message_sent"
    MESSAGE_RECEIVED = "message_received"
    STATE_CHANGED = "state_changed"
    DECISION_MADE = "decision_made"
    CHECKPOINT_CREATED = "checkpoint_created"
    ERROR_OCCURRED = "error_occurred"
    AGENT_TERMINATED = "agent_terminated"


class ExecutionEvent(BaseModel):
    """An event in the execution timeline."""

    event_id: UUID = Field(default_factory=uuid4)
    event_type: ExecutionEventType
    agent_id: UUID
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    # Event data
    data: Dict[str, Any] = Field(default_factory=dict)

    # State snapshot
    state_before: Optional[Dict[str, Any]] = None
    state_after: Optional[Dict[str, Any]] = None

    # Decision information
    decision_point: bool = Field(default=False)
    decision_data: Optional[Dict[str, Any]] = None

    # Sequence number
    sequence: int = Field(default=0)

    # Parent event (for branching)
    parent_event_id: Optional[UUID] = None

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            UUID: lambda v: str(v),
        }


class ExecutionTimeline(BaseModel):
    """A timeline of execution events."""

    timeline_id: UUID = Field(default_factory=uuid4)
    agent_id: UUID
    name: str
    description: Optional[str] = None

    # Events in chronological order
    events: List[ExecutionEvent] = Field(default_factory=list)

    # Timeline metadata
    started_at: datetime = Field(default_factory=datetime.utcnow)
    ended_at: Optional[datetime] = None
    is_branch: bool = Field(default=False)
    parent_timeline_id: Optional[UUID] = None
    branched_from_event_id: Optional[UUID] = None

    def add_event(
        self,
        event_type: ExecutionEventType,
        data: Dict[str, Any],
        state_before: Optional[Dict[str, Any]] = None,
        state_after: Optional[Dict[str, Any]] = None,
        decision_point: bool = False,
        decision_data: Optional[Dict[str, Any]] = None,
    ) -> ExecutionEvent:
        """Add an event to the timeline."""
        event = ExecutionEvent(
            event_type=event_type,
            agent_id=self.agent_id,
            data=data,
            state_before=state_before,
            state_after=state_after,
            decision_point=decision_point,
            decision_data=decision_data,
            sequence=len(self.events),
        )

        self.events.append(event)
        return event

    def get_decision_points(self) -> List[ExecutionEvent]:
        """Get all decision points in the timeline."""
        return [event for event in self.events if event.decision_point]

    def get_state_at_sequence(self, sequence: int) -> Optional[Dict[str, Any]]:
        """Get the state at a specific sequence number."""
        if sequence >= len(self.events):
            return None

        event = self.events[sequence]
        return event.state_after

    def get_events_by_type(
        self, event_type: ExecutionEventType
    ) -> List[ExecutionEvent]:
        """Get all events of a specific type."""
        return [event for event in self.events if event.event_type == event_type]


class ExecutionBranch(BaseModel):
    """A branch in execution for 'what-if' analysis."""

    branch_id: UUID = Field(default_factory=uuid4)
    name: str
    description: str

    # Source timeline and event
    source_timeline_id: UUID
    branched_from_event_id: UUID

    # New timeline for this branch
    timeline: ExecutionTimeline

    # Modified inputs for this branch
    modified_inputs: Dict[str, Any] = Field(default_factory=dict)

    created_at: datetime = Field(default_factory=datetime.utcnow)


class ExecutionComparison(BaseModel):
    """Comparison between two executions."""

    comparison_id: UUID = Field(default_factory=uuid4)
    timeline1_id: UUID
    timeline2_id: UUID

    # Differences
    state_differences: List[Dict[str, Any]] = Field(default_factory=list)
    event_differences: List[Dict[str, Any]] = Field(default_factory=list)
    outcome_differences: Dict[str, Any] = Field(default_factory=dict)

    # Metrics
    timeline1_duration_ms: float
    timeline2_duration_ms: float
    timeline1_event_count: int
    timeline2_event_count: int

    created_at: datetime = Field(default_factory=datetime.utcnow)


class TimeTravelDebugger:
    """
    Time-travel debugging system for agent executions.

    Allows:
    - Recording complete execution history
    - Jumping to any point in time
    - Replaying from checkpoints
    - Creating 'what-if' branches
    - Comparing executions
    """

    def __init__(self, storage_backend: Any = None):
        self.storage = storage_backend
        self._timelines: Dict[UUID, ExecutionTimeline] = {}
        self._branches: Dict[UUID, ExecutionBranch] = {}
        self._active_timeline: Optional[UUID] = None

    def start_recording(
        self,
        agent_id: UUID,
        name: str,
        description: Optional[str] = None,
    ) -> ExecutionTimeline:
        """Start recording a new execution timeline."""
        timeline = ExecutionTimeline(
            agent_id=agent_id,
            name=name,
            description=description,
        )

        self._timelines[timeline.timeline_id] = timeline
        self._active_timeline = timeline.timeline_id

        return timeline

    def stop_recording(self, timeline_id: UUID) -> None:
        """Stop recording a timeline."""
        if timeline_id in self._timelines:
            self._timelines[timeline_id].ended_at = datetime.utcnow()

    def record_event(
        self,
        timeline_id: UUID,
        event_type: ExecutionEventType,
        data: Dict[str, Any],
        state_before: Optional[Dict[str, Any]] = None,
        state_after: Optional[Dict[str, Any]] = None,
        is_decision_point: bool = False,
        decision_data: Optional[Dict[str, Any]] = None,
    ) -> Optional[ExecutionEvent]:
        """Record an event in a timeline."""
        timeline = self._timelines.get(timeline_id)
        if not timeline:
            return None

        return timeline.add_event(
            event_type=event_type,
            data=data,
            state_before=state_before,
            state_after=state_after,
            decision_point=is_decision_point,
            decision_data=decision_data,
        )

    def get_history(
        self,
        agent_id: UUID,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> List[ExecutionTimeline]:
        """Get execution history for an agent within a time range."""
        timelines = [
            timeline
            for timeline in self._timelines.values()
            if timeline.agent_id == agent_id
        ]

        # Filter by time range
        if start_time:
            timelines = [t for t in timelines if t.started_at >= start_time]
        if end_time:
            timelines = [
                t for t in timelines if (t.ended_at or datetime.utcnow()) <= end_time
            ]

        return timelines

    def goto_checkpoint(
        self,
        timeline_id: UUID,
        checkpoint_event_id: UUID,
    ) -> Optional[Dict[str, Any]]:
        """
        Go to a specific checkpoint in the timeline.

        Returns the state at that checkpoint.
        """
        timeline = self._timelines.get(timeline_id)
        if not timeline:
            return None

        # Find the event
        for event in timeline.events:
            if event.event_id == checkpoint_event_id:
                return event.state_after

        return None

    async def replay_from(
        self,
        timeline_id: UUID,
        checkpoint_event_id: UUID,
        modified_inputs: Optional[Dict[str, Any]] = None,
    ) -> ExecutionTimeline:
        """
        Replay execution from a checkpoint.

        If modified_inputs are provided, creates a new branch.
        """
        timeline = self._timelines.get(timeline_id)
        if not timeline:
            raise ValueError(f"Timeline {timeline_id} not found")

        # Find the checkpoint event
        checkpoint_event = None
        for event in timeline.events:
            if event.event_id == checkpoint_event_id:
                checkpoint_event = event
                break

        if not checkpoint_event:
            raise ValueError(f"Event {checkpoint_event_id} not found")

        # Create new timeline for replay
        replay_timeline = ExecutionTimeline(
            agent_id=timeline.agent_id,
            name=f"{timeline.name} (Replay)",
            is_branch=bool(modified_inputs),
            parent_timeline_id=timeline_id,
            branched_from_event_id=checkpoint_event_id,
        )

        self._timelines[replay_timeline.timeline_id] = replay_timeline

        # If modified inputs, create a branch
        if modified_inputs:
            branch = ExecutionBranch(
                name=f"Branch from {checkpoint_event.sequence}",
                description=f"Replay with modified inputs",
                source_timeline_id=timeline_id,
                branched_from_event_id=checkpoint_event_id,
                timeline=replay_timeline,
                modified_inputs=modified_inputs,
            )
            self._branches[branch.branch_id] = branch

        return replay_timeline

    def compare_executions(
        self,
        timeline1_id: UUID,
        timeline2_id: UUID,
    ) -> ExecutionComparison:
        """
        Compare two execution timelines.

        Useful for understanding how different inputs or decisions
        led to different outcomes.
        """
        timeline1 = self._timelines.get(timeline1_id)
        timeline2 = self._timelines.get(timeline2_id)

        if not timeline1 or not timeline2:
            raise ValueError("One or both timelines not found")

        # Calculate durations
        duration1 = 0.0
        if timeline1.ended_at:
            duration1 = (timeline1.ended_at - timeline1.started_at).total_seconds() * 1000

        duration2 = 0.0
        if timeline2.ended_at:
            duration2 = (timeline2.ended_at - timeline2.started_at).total_seconds() * 1000

        # Find state differences at decision points
        state_diffs = []
        decision_points1 = timeline1.get_decision_points()
        decision_points2 = timeline2.get_decision_points()

        for i, (dp1, dp2) in enumerate(zip(decision_points1, decision_points2)):
            if dp1.state_after != dp2.state_after:
                state_diffs.append(
                    {
                        "decision_point": i,
                        "event1_id": str(dp1.event_id),
                        "event2_id": str(dp2.event_id),
                        "state1": dp1.state_after,
                        "state2": dp2.state_after,
                    }
                )

        # Find event differences
        event_diffs = []
        if len(timeline1.events) != len(timeline2.events):
            event_diffs.append(
                {
                    "type": "event_count_mismatch",
                    "timeline1_count": len(timeline1.events),
                    "timeline2_count": len(timeline2.events),
                }
            )

        comparison = ExecutionComparison(
            timeline1_id=timeline1_id,
            timeline2_id=timeline2_id,
            state_differences=state_diffs,
            event_differences=event_diffs,
            timeline1_duration_ms=duration1,
            timeline2_duration_ms=duration2,
            timeline1_event_count=len(timeline1.events),
            timeline2_event_count=len(timeline2.events),
        )

        return comparison

    def visualize_execution_path(
        self,
        timeline_id: UUID,
    ) -> Dict[str, Any]:
        """
        Generate visualization data for an execution path.

        Returns a structure suitable for rendering in a UI.
        """
        timeline = self._timelines.get(timeline_id)
        if not timeline:
            raise ValueError(f"Timeline {timeline_id} not found")

        # Create nodes and edges for graph visualization
        nodes = []
        edges = []

        for i, event in enumerate(timeline.events):
            nodes.append(
                {
                    "id": str(event.event_id),
                    "label": event.event_type.value,
                    "sequence": event.sequence,
                    "timestamp": event.timestamp.isoformat(),
                    "is_decision": event.decision_point,
                }
            )

            # Add edge to next event
            if i < len(timeline.events) - 1:
                edges.append(
                    {
                        "from": str(event.event_id),
                        "to": str(timeline.events[i + 1].event_id),
                    }
                )

        return {
            "timeline_id": str(timeline_id),
            "nodes": nodes,
            "edges": edges,
            "metadata": {
                "agent_id": str(timeline.agent_id),
                "started_at": timeline.started_at.isoformat(),
                "event_count": len(timeline.events),
            },
        }

    def export_debug_session(
        self,
        timeline_id: UUID,
        output_file: str,
    ) -> None:
        """Export a debug session to a file."""
        timeline = self._timelines.get(timeline_id)
        if not timeline:
            raise ValueError(f"Timeline {timeline_id} not found")

        with open(output_file, "w") as f:
            f.write(timeline.model_dump_json(indent=2))

    def load_debug_session(self, input_file: str) -> ExecutionTimeline:
        """Load a debug session from a file."""
        with open(input_file, "r") as f:
            data = f.read()
            timeline = ExecutionTimeline.model_validate_json(data)
            self._timelines[timeline.timeline_id] = timeline
            return timeline
