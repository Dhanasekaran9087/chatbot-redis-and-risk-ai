"""
Recovery Manager for automatic fault recovery.

Provides:
- Automatic agent restart from checkpoints
- Cascading failure prevention
- Recovery orchestration
- Failover coordination
"""

import asyncio
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional
from uuid import UUID

from agentic.recovery.checkpoint_manager import Checkpoint, CheckpointManager
from agentic.recovery.retry_policy import CircuitBreakerConfig, RetryConfig, RetryWithCircuitBreaker


class RecoveryEvent:
    """Recovery event for tracking recovery operations."""

    def __init__(
        self,
        agent_id: UUID,
        event_type: str,
        checkpoint_id: Optional[str] = None,
        error: Optional[str] = None,
    ):
        self.agent_id = agent_id
        self.event_type = event_type
        self.checkpoint_id = checkpoint_id
        self.error = error
        self.timestamp = datetime.utcnow()


class RecoveryManager:
    """
    Manages automatic recovery of agents from failures.
    """

    def __init__(
        self,
        checkpoint_manager: CheckpointManager,
        max_recovery_attempts: int = 3,
        recovery_timeout_seconds: int = 60,
    ):
        self.checkpoint_manager = checkpoint_manager
        self.max_recovery_attempts = max_recovery_attempts
        self.recovery_timeout = recovery_timeout_seconds

        # Track recovery attempts
        self._recovery_attempts: Dict[UUID, int] = {}
        self._recovery_history: List[RecoveryEvent] = []

        # Recovery callbacks
        self._recovery_callbacks: Dict[UUID, Callable] = {}

    def register_recovery_callback(
        self,
        agent_id: UUID,
        callback: Callable,
    ) -> None:
        """Register a callback for agent recovery."""
        self._recovery_callbacks[agent_id] = callback

    async def recover_agent(
        self,
        agent_id: UUID,
        checkpoint_id: Optional[str] = None,
    ) -> bool:
        """
        Recover an agent from a checkpoint.

        Args:
            agent_id: ID of the agent to recover
            checkpoint_id: Specific checkpoint to restore from (or latest if None)

        Returns:
            True if recovery was successful, False otherwise
        """
        # Check if we've exceeded max recovery attempts
        attempts = self._recovery_attempts.get(agent_id, 0)
        if attempts >= self.max_recovery_attempts:
            self._log_recovery_event(
                agent_id,
                "recovery_failed",
                error="Max recovery attempts exceeded",
            )
            return False

        try:
            # Increment attempt counter
            self._recovery_attempts[agent_id] = attempts + 1

            # Load checkpoint
            if checkpoint_id:
                checkpoint = await self.checkpoint_manager.load_checkpoint(checkpoint_id)
            else:
                checkpoint = await self.checkpoint_manager.load_latest_checkpoint(agent_id)

            if not checkpoint:
                self._log_recovery_event(
                    agent_id,
                    "recovery_failed",
                    error="No checkpoint found",
                )
                return False

            # Log recovery start
            self._log_recovery_event(
                agent_id,
                "recovery_started",
                checkpoint_id=checkpoint.checkpoint_id,
            )

            # Execute recovery callback
            callback = self._recovery_callbacks.get(agent_id)
            if callback:
                await asyncio.wait_for(
                    callback(checkpoint),
                    timeout=self.recovery_timeout,
                )

            # Reset attempt counter on success
            self._recovery_attempts[agent_id] = 0

            # Log success
            self._log_recovery_event(
                agent_id,
                "recovery_completed",
                checkpoint_id=checkpoint.checkpoint_id,
            )

            return True

        except asyncio.TimeoutError:
            self._log_recovery_event(
                agent_id,
                "recovery_failed",
                error="Recovery timeout",
            )
            return False

        except Exception as e:
            self._log_recovery_event(
                agent_id,
                "recovery_failed",
                error=str(e),
            )
            return False

    async def detect_and_recover(
        self,
        agent_id: UUID,
        health_check: Callable,
    ) -> bool:
        """
        Detect if agent is unhealthy and attempt recovery.
        """
        try:
            is_healthy = await health_check()
            if not is_healthy:
                return await self.recover_agent(agent_id)
            return True
        except Exception:
            return await self.recover_agent(agent_id)

    def get_recovery_history(
        self,
        agent_id: Optional[UUID] = None,
    ) -> List[RecoveryEvent]:
        """Get recovery history, optionally filtered by agent."""
        if agent_id:
            return [e for e in self._recovery_history if e.agent_id == agent_id]
        return self._recovery_history

    def _log_recovery_event(
        self,
        agent_id: UUID,
        event_type: str,
        checkpoint_id: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        """Log a recovery event."""
        event = RecoveryEvent(
            agent_id=agent_id,
            event_type=event_type,
            checkpoint_id=checkpoint_id,
            error=error,
        )
        self._recovery_history.append(event)


class FailoverCoordinator:
    """
    Coordinates agent failover and load redistribution.
    """

    def __init__(self):
        self._standby_agents: Dict[str, List[UUID]] = {}  # agent_type -> standby agent IDs
        self._active_failovers: Dict[UUID, UUID] = {}  # failed_agent_id -> standby_agent_id

    def register_standby(
        self,
        agent_type: str,
        standby_agent_id: UUID,
    ) -> None:
        """Register a standby agent for failover."""
        if agent_type not in self._standby_agents:
            self._standby_agents[agent_type] = []
        self._standby_agents[agent_type].append(standby_agent_id)

    def get_standby_agent(
        self,
        agent_type: str,
    ) -> Optional[UUID]:
        """Get an available standby agent."""
        standby_list = self._standby_agents.get(agent_type, [])

        # Find a standby that's not currently in use
        for standby_id in standby_list:
            if standby_id not in self._active_failovers.values():
                return standby_id

        return None

    async def failover(
        self,
        failed_agent_id: UUID,
        agent_type: str,
        transfer_callback: Callable,
    ) -> Optional[UUID]:
        """
        Execute failover to a standby agent.

        Args:
            failed_agent_id: ID of the failed agent
            agent_type: Type of agent to failover to
            transfer_callback: Callback to transfer state to standby

        Returns:
            ID of the standby agent that took over, or None if failover failed
        """
        # Get standby agent
        standby_id = self.get_standby_agent(agent_type)
        if not standby_id:
            return None

        try:
            # Execute transfer
            await transfer_callback(failed_agent_id, standby_id)

            # Record failover
            self._active_failovers[failed_agent_id] = standby_id

            return standby_id

        except Exception as e:
            print(f"Failover failed: {e}")
            return None

    def clear_failover(self, failed_agent_id: UUID) -> None:
        """Clear a failover record."""
        if failed_agent_id in self._active_failovers:
            del self._active_failovers[failed_agent_id]
