"""
Metrics collection with Prometheus.

Provides:
- Agent performance metrics
- Message flow metrics
- Resource usage metrics
- Custom metrics support
"""

from typing import Dict, Optional
from uuid import UUID

from prometheus_client import Counter, Gauge, Histogram, Info, start_http_server

from config.settings import get_settings


class AgenticMetrics:
    """
    Metrics collector for the agentic framework.
    """

    def __init__(self):
        self.settings = get_settings()

        # Agent metrics
        self.agent_count = Gauge(
            "agentic_agents_total",
            "Total number of agents",
            ["agent_type", "status"],
        )

        self.agent_lifecycle_events = Counter(
            "agentic_agent_lifecycle_events_total",
            "Total agent lifecycle events",
            ["event", "agent_type"],
        )

        self.agent_tasks_active = Gauge(
            "agentic_agent_tasks_active",
            "Number of active tasks per agent",
            ["agent_id", "agent_type"],
        )

        self.agent_tasks_total = Counter(
            "agentic_agent_tasks_total",
            "Total number of tasks executed",
            ["agent_id", "agent_type", "status"],
        )

        self.agent_task_duration = Histogram(
            "agentic_agent_task_duration_seconds",
            "Task execution duration",
            ["agent_id", "agent_type"],
            buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
        )

        self.agent_errors = Counter(
            "agentic_agent_errors_total",
            "Total number of agent errors",
            ["agent_id", "agent_type", "error_type"],
        )

        # Message metrics
        self.messages_sent = Counter(
            "agentic_messages_sent_total",
            "Total messages sent",
            ["sender_type", "recipient_type", "message_type"],
        )

        self.messages_received = Counter(
            "agentic_messages_received_total",
            "Total messages received",
            ["sender_type", "recipient_type", "message_type"],
        )

        self.message_latency = Histogram(
            "agentic_message_latency_seconds",
            "Message delivery latency",
            ["message_type"],
            buckets=(0.01, 0.05, 0.1, 0.5, 1.0, 2.5, 5.0),
        )

        self.message_size = Histogram(
            "agentic_message_size_bytes",
            "Message size in bytes",
            ["message_type"],
            buckets=(100, 500, 1000, 5000, 10000, 50000, 100000),
        )

        # Recovery metrics
        self.checkpoints_created = Counter(
            "agentic_checkpoints_created_total",
            "Total checkpoints created",
            ["agent_id"],
        )

        self.recoveries_attempted = Counter(
            "agentic_recoveries_attempted_total",
            "Total recovery attempts",
            ["agent_id", "status"],
        )

        self.recovery_duration = Histogram(
            "agentic_recovery_duration_seconds",
            "Recovery operation duration",
            buckets=(1.0, 5.0, 10.0, 30.0, 60.0),
        )

        # LLM metrics
        self.llm_requests = Counter(
            "agentic_llm_requests_total",
            "Total LLM requests",
            ["provider", "model", "status"],
        )

        self.llm_latency = Histogram(
            "agentic_llm_latency_seconds",
            "LLM request latency",
            ["provider", "model"],
            buckets=(0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0),
        )

        self.llm_tokens = Counter(
            "agentic_llm_tokens_total",
            "Total tokens used",
            ["provider", "model", "token_type"],
        )

        # Memory metrics
        self.memory_operations = Counter(
            "agentic_memory_operations_total",
            "Total memory operations",
            ["operation_type", "memory_type"],
        )

        self.memory_size = Gauge(
            "agentic_memory_size_entries",
            "Number of entries in memory",
            ["agent_id", "memory_type"],
        )

        # Tool metrics
        self.tool_executions = Counter(
            "agentic_tool_executions_total",
            "Total tool executions",
            ["tool_name", "status"],
        )

        self.tool_execution_duration = Histogram(
            "agentic_tool_execution_duration_ms",
            "Tool execution duration in milliseconds",
            ["tool_name"],
            buckets=(10, 50, 100, 500, 1000, 5000, 10000),
        )

        # System info
        self.system_info = Info("agentic_system", "System information")
        self.system_info.info(
            {
                "version": self.settings.app_version,
                "environment": self.settings.environment.value,
            }
        )

    def record_agent_lifecycle_event(
        self, event: str, agent_id: str, agent_type: str
    ) -> None:
        """Record agent lifecycle event."""
        self.agent_lifecycle_events.labels(event=event, agent_type=agent_type).inc()

    def record_agent_registered(self, agent_type: str, status: str) -> None:
        """Record agent registration."""
        self.agent_count.labels(agent_type=agent_type, status=status).inc()

    def record_agent_task_started(self, agent_id: UUID, agent_type: str) -> None:
        """Record task start."""
        self.agent_tasks_active.labels(
            agent_id=str(agent_id), agent_type=agent_type
        ).inc()

    def record_agent_task_completed(
        self,
        agent_id: UUID,
        agent_type: str,
        duration_seconds: float,
        success: bool,
    ) -> None:
        """Record task completion."""
        # Decrement active tasks
        self.agent_tasks_active.labels(
            agent_id=str(agent_id), agent_type=agent_type
        ).dec()

        # Increment total tasks
        status = "success" if success else "failure"
        self.agent_tasks_total.labels(
            agent_id=str(agent_id), agent_type=agent_type, status=status
        ).inc()

        # Record duration
        self.agent_task_duration.labels(
            agent_id=str(agent_id), agent_type=agent_type
        ).observe(duration_seconds)

    def record_agent_error(
        self, agent_id: UUID, agent_type: str, error_type: str
    ) -> None:
        """Record agent error."""
        self.agent_errors.labels(
            agent_id=str(agent_id), agent_type=agent_type, error_type=error_type
        ).inc()

    def record_message_sent(
        self,
        sender_type: str,
        recipient_type: str,
        message_type: str,
        size_bytes: int,
    ) -> None:
        """Record message sent."""
        self.messages_sent.labels(
            sender_type=sender_type,
            recipient_type=recipient_type,
            message_type=message_type,
        ).inc()

        self.message_size.labels(message_type=message_type).observe(size_bytes)

    def record_message_latency(
        self, message_type: str, latency_seconds: float
    ) -> None:
        """Record message latency."""
        self.message_latency.labels(message_type=message_type).observe(latency_seconds)

    def record_checkpoint_created(self, agent_id: UUID) -> None:
        """Record checkpoint creation."""
        self.checkpoints_created.labels(agent_id=str(agent_id)).inc()

    def record_recovery_attempt(
        self, agent_id: UUID, success: bool, duration_seconds: float
    ) -> None:
        """Record recovery attempt."""
        status = "success" if success else "failure"
        self.recoveries_attempted.labels(agent_id=str(agent_id), status=status).inc()
        self.recovery_duration.observe(duration_seconds)

    def record_llm_request(
        self,
        provider: str,
        model: str,
        success: bool,
        latency_seconds: float,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> None:
        """Record LLM request."""
        status = "success" if success else "failure"
        self.llm_requests.labels(provider=provider, model=model, status=status).inc()
        self.llm_latency.labels(provider=provider, model=model).observe(latency_seconds)
        self.llm_tokens.labels(
            provider=provider, model=model, token_type="prompt"
        ).inc(prompt_tokens)
        self.llm_tokens.labels(
            provider=provider, model=model, token_type="completion"
        ).inc(completion_tokens)

    def record_memory_operation(
        self, operation_type: str, memory_type: str
    ) -> None:
        """Record memory operation."""
        self.memory_operations.labels(
            operation_type=operation_type, memory_type=memory_type
        ).inc()

    def record_tool_execution(
        self, tool_name: str, status: str, duration_ms: float
    ) -> None:
        """Record tool execution."""
        self.tool_executions.labels(tool_name=tool_name, status=status).inc()
        self.tool_execution_duration.labels(tool_name=tool_name).observe(duration_ms)

    def start_metrics_server(self, port: Optional[int] = None) -> None:
        """Start Prometheus metrics HTTP server."""
        port = port or self.settings.prometheus_port
        start_http_server(port)


# Global metrics instance
_global_metrics: Optional[AgenticMetrics] = None


def get_metrics() -> AgenticMetrics:
    """Get the global metrics instance."""
    global _global_metrics
    if _global_metrics is None:
        _global_metrics = AgenticMetrics()
    return _global_metrics
