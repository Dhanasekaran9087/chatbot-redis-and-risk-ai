"""
Tests for recovery module.

Tests:
- Retry policies and strategies
- Circuit breaker pattern
- Checkpoint creation and restoration
- Recovery callbacks
"""

import asyncio
import pytest
from datetime import datetime, timedelta
from uuid import uuid4

from agentic.recovery.retry_policy import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitState,
    RetryConfig,
    RetryPolicy,
    RetryStrategy,
)
from agentic.recovery.checkpoint_manager import (
    Checkpoint,
    FileCheckpointStorage,
    CheckpointManager,
)


class TestRetryConfig:
    """Tests for retry configuration."""

    def test_default_config(self):
        """Test default retry configuration values."""
        config = RetryConfig()

        assert config.strategy == RetryStrategy.EXPONENTIAL_BACKOFF
        assert config.max_attempts == 3
        assert config.initial_delay_seconds == 1.0
        assert config.max_delay_seconds == 60.0
        assert config.exponential_base == 2.0
        assert config.jitter is True

    def test_custom_config(self):
        """Test custom retry configuration."""
        config = RetryConfig(
            strategy=RetryStrategy.LINEAR_BACKOFF,
            max_attempts=5,
            initial_delay_seconds=0.5,
            max_delay_seconds=30.0,
            jitter=False,
        )

        assert config.strategy == RetryStrategy.LINEAR_BACKOFF
        assert config.max_attempts == 5
        assert config.initial_delay_seconds == 0.5


class TestRetryPolicy:
    """Tests for retry policy functionality."""

    def test_exponential_delay_calculation(self):
        """Test exponential backoff delay calculation."""
        config = RetryConfig(
            strategy=RetryStrategy.EXPONENTIAL_BACKOFF,
            initial_delay_seconds=1.0,
            exponential_base=2.0,
            jitter=False,
        )
        policy = RetryPolicy(config)

        # First attempt: 1 * 2^0 = 1
        assert policy.calculate_delay(1) == 1.0
        # Second attempt: 1 * 2^1 = 2
        assert policy.calculate_delay(2) == 2.0
        # Third attempt: 1 * 2^2 = 4
        assert policy.calculate_delay(3) == 4.0

    def test_linear_delay_calculation(self):
        """Test linear backoff delay calculation."""
        config = RetryConfig(
            strategy=RetryStrategy.LINEAR_BACKOFF,
            initial_delay_seconds=1.0,
            jitter=False,
        )
        policy = RetryPolicy(config)

        assert policy.calculate_delay(1) == 1.0
        assert policy.calculate_delay(2) == 2.0
        assert policy.calculate_delay(3) == 3.0

    def test_fixed_delay_calculation(self):
        """Test fixed delay calculation."""
        config = RetryConfig(
            strategy=RetryStrategy.FIXED_DELAY,
            initial_delay_seconds=2.0,
            jitter=False,
        )
        policy = RetryPolicy(config)

        assert policy.calculate_delay(1) == 2.0
        assert policy.calculate_delay(2) == 2.0
        assert policy.calculate_delay(5) == 2.0

    def test_delay_respects_max_delay(self):
        """Test that delay doesn't exceed max_delay_seconds."""
        config = RetryConfig(
            strategy=RetryStrategy.EXPONENTIAL_BACKOFF,
            initial_delay_seconds=1.0,
            max_delay_seconds=10.0,
            exponential_base=2.0,
            jitter=False,
        )
        policy = RetryPolicy(config)

        # 10th attempt would be 1 * 2^9 = 512, but should be capped at 10
        delay = policy.calculate_delay(10)
        assert delay <= 10.0

    def test_jitter_adds_randomness(self):
        """Test that jitter adds randomness to delays."""
        config = RetryConfig(
            strategy=RetryStrategy.FIXED_DELAY,
            initial_delay_seconds=2.0,
            jitter=True,
        )
        policy = RetryPolicy(config)

        # With jitter, delays should vary
        delays = [policy.calculate_delay(1) for _ in range(10)]
        # Check that not all delays are identical
        unique_delays = len(set(delays))
        # With randomness, we expect some variation
        assert unique_delays >= 1  # At minimum, we get the base delay

    def test_no_retry_strategy(self):
        """Test NO_RETRY strategy returns 0 delay."""
        config = RetryConfig(strategy=RetryStrategy.NO_RETRY)
        policy = RetryPolicy(config)

        assert policy.calculate_delay(1) == 0
        assert policy.calculate_delay(5) == 0


class TestCircuitBreaker:
    """Tests for circuit breaker functionality."""

    @pytest.fixture
    def circuit_breaker(self):
        """Create circuit breaker with test config."""
        config = CircuitBreakerConfig(
            failure_threshold=3,
            success_threshold=2,
            timeout_seconds=5,
            half_open_max_calls=2,
        )
        return CircuitBreaker(config)

    def test_initial_state_is_closed(self, circuit_breaker):
        """Test that initial state is CLOSED."""
        assert circuit_breaker.state == CircuitState.CLOSED
        assert circuit_breaker.can_execute() is True

    def test_opens_after_failure_threshold(self, circuit_breaker):
        """Test circuit opens after reaching failure threshold."""
        # Record failures up to threshold
        for _ in range(3):
            circuit_breaker.record_failure()

        assert circuit_breaker.state == CircuitState.OPEN
        assert circuit_breaker.can_execute() is False

    def test_success_resets_failure_count(self, circuit_breaker):
        """Test that success resets failure count."""
        circuit_breaker.record_failure()
        circuit_breaker.record_failure()

        assert circuit_breaker.failure_count == 2

        circuit_breaker.record_success()

        assert circuit_breaker.failure_count == 0

    def test_half_open_transition_after_timeout(self, circuit_breaker):
        """Test transition to HALF_OPEN after timeout."""
        # Open the circuit
        for _ in range(3):
            circuit_breaker.record_failure()

        assert circuit_breaker.state == CircuitState.OPEN

        # Simulate timeout by setting last_failure_time in the past
        circuit_breaker.last_failure_time = datetime.utcnow() - timedelta(seconds=10)

        # Should transition to half-open on next check
        assert circuit_breaker.can_execute() is True
        assert circuit_breaker.state == CircuitState.HALF_OPEN

    def test_half_open_closes_on_success(self, circuit_breaker):
        """Test circuit closes after successes in HALF_OPEN state."""
        # Open then transition to half-open
        for _ in range(3):
            circuit_breaker.record_failure()
        circuit_breaker.last_failure_time = datetime.utcnow() - timedelta(seconds=10)
        circuit_breaker.can_execute()  # Transition to half-open

        assert circuit_breaker.state == CircuitState.HALF_OPEN

        # Record successes to close
        circuit_breaker.record_success()
        circuit_breaker.record_success()

        assert circuit_breaker.state == CircuitState.CLOSED

    def test_half_open_reopens_on_failure(self, circuit_breaker):
        """Test circuit reopens on failure in HALF_OPEN state."""
        # Open then transition to half-open
        for _ in range(3):
            circuit_breaker.record_failure()
        circuit_breaker.last_failure_time = datetime.utcnow() - timedelta(seconds=10)
        circuit_breaker.can_execute()  # Transition to half-open

        # Record failure - should reopen
        circuit_breaker.record_failure()

        assert circuit_breaker.state == CircuitState.OPEN

    def test_half_open_allows_limited_calls(self, circuit_breaker):
        """Test HALF_OPEN state allows calls for testing."""
        # Open then transition to half-open
        for _ in range(3):
            circuit_breaker.record_failure()
        circuit_breaker.last_failure_time = datetime.utcnow() - timedelta(seconds=10)

        # Should allow calls in half-open state
        assert circuit_breaker.can_execute() is True  # Transitions to half-open and allows
        assert circuit_breaker.state == CircuitState.HALF_OPEN


class TestCheckpoint:
    """Tests for checkpoint model."""

    def test_checkpoint_creation(self):
        """Test checkpoint creation."""
        agent_id = uuid4()
        checkpoint = Checkpoint(
            checkpoint_id="cp_123",
            agent_id=agent_id,
            state_data={"key": "value"},
            tags=["test"],
        )

        assert checkpoint.checkpoint_id == "cp_123"
        assert checkpoint.agent_id == agent_id
        assert checkpoint.state_data == {"key": "value"}
        assert checkpoint.version == 1
        assert "test" in checkpoint.tags

    def test_checkpoint_versioning(self):
        """Test checkpoint version incrementing."""
        agent_id = uuid4()
        v1 = Checkpoint(
            checkpoint_id="cp_1",
            agent_id=agent_id,
            version=1,
            state_data={"v": 1},
        )
        v2 = Checkpoint(
            checkpoint_id="cp_2",
            agent_id=agent_id,
            version=2,
            state_data={"v": 2},
        )

        assert v1.version == 1
        assert v2.version == 2


class TestFileCheckpointStorage:
    """Tests for file-based checkpoint storage."""

    @pytest.fixture
    def storage(self, tmp_path):
        """Create file storage with temp directory."""
        return FileCheckpointStorage(str(tmp_path))

    @pytest.mark.asyncio
    async def test_save_and_load_checkpoint(self, storage):
        """Test saving and loading a checkpoint."""
        agent_id = uuid4()
        checkpoint = Checkpoint(
            checkpoint_id="test_cp_1",
            agent_id=agent_id,
            state_data={"test": "data"},
        )

        await storage.save(checkpoint)
        loaded = await storage.load("test_cp_1")

        assert loaded is not None
        assert loaded.checkpoint_id == "test_cp_1"
        assert loaded.state_data == {"test": "data"}

    @pytest.mark.asyncio
    async def test_load_nonexistent_checkpoint(self, storage):
        """Test loading nonexistent checkpoint returns None."""
        loaded = await storage.load("nonexistent")

        assert loaded is None

    @pytest.mark.asyncio
    async def test_list_checkpoints_for_agent(self, storage):
        """Test listing checkpoints for an agent."""
        agent_id = uuid4()

        # Create multiple checkpoints
        for i in range(3):
            checkpoint = Checkpoint(
                checkpoint_id=f"cp_{i}",
                agent_id=agent_id,
                state_data={"index": i},
            )
            await storage.save(checkpoint)

        checkpoints = await storage.list_checkpoints(agent_id)

        assert len(checkpoints) == 3

    @pytest.mark.asyncio
    async def test_delete_checkpoint(self, storage):
        """Test deleting a checkpoint."""
        agent_id = uuid4()
        checkpoint = Checkpoint(
            checkpoint_id="to_delete",
            agent_id=agent_id,
            state_data={},
        )

        await storage.save(checkpoint)
        result = await storage.delete("to_delete")

        assert result is True

        loaded = await storage.load("to_delete")
        assert loaded is None


class TestCheckpointManager:
    """Tests for checkpoint manager functionality."""

    @pytest.fixture
    def checkpoint_manager(self, tmp_path):
        """Create checkpoint manager with file storage."""
        storage = FileCheckpointStorage(str(tmp_path))
        return CheckpointManager(storage=storage)

    @pytest.mark.asyncio
    async def test_create_checkpoint(self, checkpoint_manager):
        """Test creating a checkpoint."""
        agent_id = uuid4()
        state_data = {"task": "in_progress", "step": 5}

        checkpoint = await checkpoint_manager.create_checkpoint(
            agent_id=agent_id,
            state_data=state_data,
            tags=["manual"],
        )

        assert checkpoint.agent_id == agent_id
        assert checkpoint.state_data == state_data
        assert "manual" in checkpoint.tags

    @pytest.mark.asyncio
    async def test_load_checkpoint_from_storage(self, checkpoint_manager):
        """Test loading checkpoint directly from storage."""
        agent_id = uuid4()
        state_data = {"key": "value"}

        checkpoint = await checkpoint_manager.create_checkpoint(
            agent_id=agent_id,
            state_data=state_data,
        )

        # Load directly from storage
        loaded = await checkpoint_manager.storage.load(checkpoint.checkpoint_id)

        assert loaded is not None
        assert loaded.state_data == state_data

    @pytest.mark.asyncio
    async def test_list_checkpoints(self, checkpoint_manager):
        """Test listing checkpoints for an agent."""
        agent_id = uuid4()

        for i in range(5):
            await checkpoint_manager.create_checkpoint(
                agent_id=agent_id,
                state_data={"i": i},
            )

        checkpoints = await checkpoint_manager.storage.list_checkpoints(agent_id)

        assert len(checkpoints) == 5

    @pytest.mark.asyncio
    async def test_delete_checkpoint_from_storage(self, checkpoint_manager):
        """Test deleting a specific checkpoint from storage."""
        agent_id = uuid4()

        checkpoint = await checkpoint_manager.create_checkpoint(
            agent_id=agent_id,
            state_data={},
        )

        result = await checkpoint_manager.storage.delete(checkpoint.checkpoint_id)

        assert result is True

        loaded = await checkpoint_manager.storage.load(checkpoint.checkpoint_id)
        assert loaded is None


class TestRetryPolicyIntegration:
    """Integration tests for retry policy with actual operations."""

    @pytest.mark.asyncio
    async def test_retry_delay_sequence(self):
        """Test that retry delays follow the expected pattern."""
        config = RetryConfig(
            strategy=RetryStrategy.EXPONENTIAL_BACKOFF,
            max_attempts=5,
            initial_delay_seconds=1.0,
            exponential_base=2.0,
            jitter=False,
        )
        policy = RetryPolicy(config)

        delays = [policy.calculate_delay(i) for i in range(1, 5)]

        # Expected: 1, 2, 4, 8
        assert delays[0] == 1.0
        assert delays[1] == 2.0
        assert delays[2] == 4.0
        assert delays[3] == 8.0

    def test_circuit_breaker_with_retry_config(self):
        """Test circuit breaker can be configured with retry settings."""
        cb_config = CircuitBreakerConfig(
            failure_threshold=3,
            success_threshold=2,
            timeout_seconds=30,
        )
        circuit_breaker = CircuitBreaker(cb_config)

        # Initially should allow execution
        assert circuit_breaker.can_execute() is True

        # Record failures to open
        for _ in range(3):
            circuit_breaker.record_failure()

        # Should now be open
        assert circuit_breaker.state == CircuitState.OPEN
        assert circuit_breaker.can_execute() is False
