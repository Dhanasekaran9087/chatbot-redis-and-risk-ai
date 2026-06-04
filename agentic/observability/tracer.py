"""
Distributed tracing with OpenTelemetry.

Provides:
- Span creation and management
- Trace context propagation
- Integration with Jaeger/Zipkin
- Automatic instrumentation
"""

from contextlib import contextmanager
from typing import Any, Dict, Optional
from uuid import UUID

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode

from config.settings import get_settings


class AgenticTracer:
    """
    Tracer for the agentic framework with OpenTelemetry integration.
    """

    def __init__(self):
        self.settings = get_settings()
        self._tracer: Optional[trace.Tracer] = None
        self._provider: Optional[TracerProvider] = None
        self._initialized = False

    def initialize(self) -> None:
        """Initialize the tracer with OpenTelemetry."""
        if self._initialized:
            return

        # Create resource
        resource = Resource.create(
            {
                "service.name": self.settings.app_name,
                "service.version": self.settings.app_version,
                "deployment.environment": self.settings.environment.value,
            }
        )

        # Create tracer provider
        self._provider = TracerProvider(resource=resource)

        # Add span processor with OTLP exporter
        if self.settings.enable_tracing and self.settings.otlp_endpoint:
            otlp_exporter = OTLPSpanExporter(endpoint=self.settings.otlp_endpoint)
            span_processor = BatchSpanProcessor(otlp_exporter)
            self._provider.add_span_processor(span_processor)

        # Set global tracer provider
        trace.set_tracer_provider(self._provider)

        # Get tracer
        self._tracer = trace.get_tracer(__name__)

        self._initialized = True

    def get_tracer(self) -> trace.Tracer:
        """Get the OpenTelemetry tracer."""
        if not self._initialized:
            self.initialize()
        return self._tracer

    @contextmanager
    def start_span(
        self,
        name: str,
        attributes: Optional[Dict[str, Any]] = None,
        agent_id: Optional[UUID] = None,
    ):
        """
        Start a new span with context manager.

        Example:
            with tracer.start_span("process_task", agent_id=agent.id) as span:
                # do work
                span.set_attribute("result", "success")
        """
        if not self._initialized:
            self.initialize()

        span_attributes = attributes or {}

        # Add agent ID if provided
        if agent_id:
            span_attributes["agent.id"] = str(agent_id)

        with self._tracer.start_as_current_span(name) as span:
            # Set attributes
            for key, value in span_attributes.items():
                span.set_attribute(key, value)

            try:
                yield span
                # Set success status
                span.set_status(Status(StatusCode.OK))
            except Exception as e:
                # Set error status
                span.set_status(Status(StatusCode.ERROR, str(e)))
                span.record_exception(e)
                raise

    def trace_agent_operation(
        self,
        operation_name: str,
        agent_id: UUID,
        agent_type: str,
    ):
        """
        Decorator for tracing agent operations.

        Example:
            @tracer.trace_agent_operation("process", agent_id, "executor")
            async def process(self, data):
                ...
        """

        def decorator(func):
            async def wrapper(*args, **kwargs):
                with self.start_span(
                    operation_name,
                    attributes={
                        "agent.id": str(agent_id),
                        "agent.type": agent_type,
                    },
                ):
                    return await func(*args, **kwargs)

            return wrapper

        return decorator

    def shutdown(self) -> None:
        """Shutdown the tracer and flush spans."""
        if self._provider:
            self._provider.shutdown()


# Global tracer instance
_global_tracer: Optional[AgenticTracer] = None


def get_tracer() -> AgenticTracer:
    """Get the global tracer instance."""
    global _global_tracer
    if _global_tracer is None:
        _global_tracer = AgenticTracer()
        _global_tracer.initialize()
    return _global_tracer
