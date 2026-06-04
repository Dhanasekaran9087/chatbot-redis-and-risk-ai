"""
Tool manager for agent integration.

Provides:
- High-level tool execution interface
- Tool discovery and selection
- Permission management
- Execution history and analytics
- Tool chaining
"""

import asyncio
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel

from agentic.observability.logger import AgenticLogger
from agentic.observability.metrics import get_metrics
from agentic.observability.tracer import get_tracer
from agentic.tools.base_tool import (
    BaseTool,
    ToolCategory,
    ToolExecutionContext,
    ToolExecutionResult,
    ToolExecutionStatus,
    ToolPermission,
)
from agentic.tools.tool_registry import ToolNotFoundError, ToolRegistry, get_tool_registry


class ToolExecutionHistory(BaseModel):
    """History of tool executions."""

    execution_id: UUID
    tool_name: str
    agent_id: UUID
    parameters: Dict[str, Any]
    result: ToolExecutionResult
    timestamp: datetime


class ToolManager:
    """
    Manager for agent tool integration.

    Features:
    - Tool execution with tracing
    - Permission checking
    - Execution history
    - Tool recommendations
    - Parallel tool execution
    """

    def __init__(
        self,
        registry: Optional[ToolRegistry] = None,
    ):
        self.logger = AgenticLogger(__name__)
        self.metrics = get_metrics()
        self.tracer = get_tracer()

        self.registry = registry or get_tool_registry()

        # Execution history
        self._execution_history: List[ToolExecutionHistory] = []
        self._history_by_agent: Dict[UUID, List[ToolExecutionHistory]] = defaultdict(
            list
        )
        self._history_by_tool: Dict[str, List[ToolExecutionHistory]] = defaultdict(list)

    async def execute_tool(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        agent_id: UUID,
        session_id: Optional[UUID] = None,
        user_id: Optional[str] = None,
        permissions: Optional[List[ToolPermission]] = None,
        trace_id: Optional[str] = None,
    ) -> ToolExecutionResult:
        """
        Execute a tool with full tracking and tracing.

        Args:
            tool_name: Name of tool to execute
            parameters: Tool parameters
            agent_id: Agent executing the tool
            session_id: Optional session ID
            user_id: Optional user ID
            permissions: Available permissions
            trace_id: Optional trace ID

        Returns:
            Execution result
        """
        with self.tracer.start_span(
            name=f"tool.execute.{tool_name}",
            attributes={
                "tool.name": tool_name,
                "agent.id": str(agent_id),
                "session.id": str(session_id) if session_id else None,
            },
        ):
            # Create execution context
            context = ToolExecutionContext(
                agent_id=agent_id,
                session_id=session_id,
                user_id=user_id,
                permissions=permissions or [],
                trace_id=trace_id,
            )

            # Execute via registry
            try:
                result = await self.registry.execute_tool(
                    tool_name=tool_name,
                    parameters=parameters,
                    context=context,
                )

                # Record metrics
                self.metrics.record_tool_execution(
                    tool_name=tool_name,
                    status=result.status.value,
                    duration_ms=result.duration_ms,
                )

                # Add to history
                history_entry = ToolExecutionHistory(
                    execution_id=result.execution_id,
                    tool_name=tool_name,
                    agent_id=agent_id,
                    parameters=parameters,
                    result=result,
                    timestamp=datetime.utcnow(),
                )

                self._execution_history.append(history_entry)
                self._history_by_agent[agent_id].append(history_entry)
                self._history_by_tool[tool_name].append(history_entry)

                # Log execution
                self.logger.info(
                    "tool_executed",
                    tool_name=tool_name,
                    agent_id=agent_id,
                    status=result.status.value,
                    duration_ms=result.duration_ms,
                    execution_id=result.execution_id,
                )

                return result

            except ToolNotFoundError as e:
                # Tool not found
                error_result = ToolExecutionResult(
                    tool_name=tool_name,
                    status=ToolExecutionStatus.FAILURE,
                    error=str(e),
                    started_at=datetime.utcnow(),
                    completed_at=datetime.utcnow(),
                    duration_ms=0,
                )

                self.logger.error(
                    "tool_not_found",
                    tool_name=tool_name,
                    agent_id=agent_id,
                )

                return error_result

    async def execute_tools_parallel(
        self,
        tool_calls: List[Dict[str, Any]],
        agent_id: UUID,
        permissions: Optional[List[ToolPermission]] = None,
    ) -> List[ToolExecutionResult]:
        """
        Execute multiple tools in parallel.

        Args:
            tool_calls: List of tool calls with 'name' and 'parameters'
            agent_id: Agent executing tools
            permissions: Available permissions

        Returns:
            List of execution results in same order as input
        """
        tasks = []

        for call in tool_calls:
            task = self.execute_tool(
                tool_name=call["name"],
                parameters=call.get("parameters", {}),
                agent_id=agent_id,
                permissions=permissions,
            )
            tasks.append(task)

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Convert exceptions to error results
        formatted_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                formatted_results.append(
                    ToolExecutionResult(
                        tool_name=tool_calls[i]["name"],
                        status=ToolExecutionStatus.FAILURE,
                        error=str(result),
                        started_at=datetime.utcnow(),
                        completed_at=datetime.utcnow(),
                        duration_ms=0,
                    )
                )
            else:
                formatted_results.append(result)

        return formatted_results

    async def execute_tool_chain(
        self,
        tool_chain: List[Dict[str, Any]],
        agent_id: UUID,
        permissions: Optional[List[ToolPermission]] = None,
    ) -> List[ToolExecutionResult]:
        """
        Execute tools in sequence, passing outputs to next tool.

        Args:
            tool_chain: List of tool calls, each can reference previous outputs
            agent_id: Agent executing tools
            permissions: Available permissions

        Returns:
            List of execution results
        """
        results = []
        outputs = {}

        for i, call in enumerate(tool_chain):
            # Resolve parameter references to previous outputs
            parameters = self._resolve_parameters(
                call.get("parameters", {}),
                outputs,
            )

            # Execute tool
            result = await self.execute_tool(
                tool_name=call["name"],
                parameters=parameters,
                agent_id=agent_id,
                permissions=permissions,
            )

            results.append(result)

            # Store output for next tool
            outputs[f"step_{i}"] = result.output
            outputs[call["name"]] = result.output

            # Stop if tool failed
            if not result.success:
                self.logger.warning(
                    "tool_chain_stopped",
                    step=i,
                    tool_name=call["name"],
                    error=result.error,
                )
                break

        return results

    def _resolve_parameters(
        self,
        parameters: Dict[str, Any],
        outputs: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Resolve parameter references to previous outputs.

        Supports syntax: $output.step_0, $output.tool_name
        """
        resolved = {}

        for key, value in parameters.items():
            if isinstance(value, str) and value.startswith("$output."):
                # Reference to previous output
                ref = value[8:]  # Remove '$output.'
                resolved[key] = outputs.get(ref)
            else:
                resolved[key] = value

        return resolved

    def discover_tools(
        self,
        category: Optional[ToolCategory] = None,
        tags: Optional[List[str]] = None,
        permissions: Optional[List[ToolPermission]] = None,
    ) -> List[BaseTool]:
        """
        Discover available tools.

        Args:
            category: Filter by category
            tags: Filter by tags
            permissions: Only return tools with these permissions

        Returns:
            List of matching tools
        """
        return self.registry.list_tools(
            category=category,
            tags=tags,
            required_permissions=permissions,
        )

    def search_tools(
        self,
        query: str,
        category: Optional[ToolCategory] = None,
    ) -> List[BaseTool]:
        """
        Search for tools by query.

        Args:
            query: Search query
            category: Optional category filter

        Returns:
            List of matching tools
        """
        return self.registry.search_tools(query=query, category=category)

    def get_tool_info(self, tool_name: str) -> Optional[Dict[str, Any]]:
        """
        Get detailed information about a tool.

        Args:
            tool_name: Tool name

        Returns:
            Tool information or None if not found
        """
        tool = self.registry.get_tool(tool_name)
        if not tool:
            return None

        return {
            "name": tool.metadata.name,
            "display_name": tool.metadata.display_name,
            "description": tool.metadata.description,
            "category": tool.metadata.category.value,
            "version": tool.metadata.version,
            "author": tool.metadata.author,
            "tags": tool.metadata.tags,
            "required_permissions": [p.value for p in tool.metadata.required_permissions],
            "is_dangerous": tool.metadata.is_dangerous,
            "requires_confirmation": tool.metadata.requires_confirmation,
            "timeout_seconds": tool.metadata.timeout_seconds,
            "rate_limit_per_minute": tool.metadata.rate_limit_per_minute,
            "parameters": [
                {
                    "name": p.name,
                    "type": p.type.value,
                    "description": p.description,
                    "required": p.required,
                    "default": p.default,
                }
                for p in tool.get_parameters()
            ],
        }

    def recommend_tools(
        self,
        agent_id: UUID,
        task_description: str,
        max_recommendations: int = 5,
    ) -> List[BaseTool]:
        """
        Recommend tools based on task and agent history.

        Args:
            agent_id: Agent ID
            task_description: Description of task
            max_recommendations: Maximum tools to recommend

        Returns:
            List of recommended tools
        """
        # Simple keyword-based recommendation
        tools = self.registry.search_tools(task_description, max_results=max_recommendations)

        # Boost tools the agent has used successfully before
        agent_history = self._history_by_agent.get(agent_id, [])
        successful_tools = {
            h.tool_name
            for h in agent_history
            if h.result.status == ToolExecutionStatus.SUCCESS
        }

        # Sort: successful tools first, then by search relevance
        tools.sort(key=lambda t: (t.metadata.name in successful_tools), reverse=True)

        return tools[:max_recommendations]

    def get_execution_history(
        self,
        agent_id: Optional[UUID] = None,
        tool_name: Optional[str] = None,
        limit: int = 100,
    ) -> List[ToolExecutionHistory]:
        """
        Get execution history.

        Args:
            agent_id: Filter by agent
            tool_name: Filter by tool
            limit: Maximum results

        Returns:
            List of execution history entries
        """
        if agent_id:
            history = self._history_by_agent.get(agent_id, [])
        elif tool_name:
            history = self._history_by_tool.get(tool_name, [])
        else:
            history = self._execution_history

        return history[-limit:]

    def get_statistics(
        self,
        agent_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """
        Get tool execution statistics.

        Args:
            agent_id: Optional agent filter

        Returns:
            Statistics dictionary
        """
        if agent_id:
            history = self._history_by_agent.get(agent_id, [])
        else:
            history = self._execution_history

        if not history:
            return {
                "total_executions": 0,
                "success_rate": 0.0,
                "average_duration_ms": 0.0,
                "most_used_tools": [],
            }

        total = len(history)
        successful = sum(
            1 for h in history if h.result.status == ToolExecutionStatus.SUCCESS
        )
        success_rate = successful / total if total > 0 else 0.0

        total_duration = sum(h.result.duration_ms for h in history)
        avg_duration = total_duration / total if total > 0 else 0.0

        # Most used tools
        tool_counts = defaultdict(int)
        for h in history:
            tool_counts[h.tool_name] += 1

        most_used = sorted(
            tool_counts.items(),
            key=lambda x: x[1],
            reverse=True,
        )[:10]

        return {
            "total_executions": total,
            "successful_executions": successful,
            "failed_executions": total - successful,
            "success_rate": success_rate,
            "average_duration_ms": avg_duration,
            "most_used_tools": [
                {"name": name, "count": count} for name, count in most_used
            ],
        }

    async def register_tool(self, tool: BaseTool, replace: bool = False) -> None:
        """
        Register a new tool.

        Args:
            tool: Tool to register
            replace: Whether to replace existing tool
        """
        await self.registry.register(tool, replace=replace)

        self.logger.info(
            "tool_registered_via_manager",
            tool_name=tool.metadata.name,
        )

    async def unregister_tool(self, tool_name: str) -> bool:
        """
        Unregister a tool.

        Args:
            tool_name: Name of tool to unregister

        Returns:
            True if tool was unregistered, False if not found
        """
        result = await self.registry.unregister(tool_name)

        if result:
            self.logger.info(
                "tool_unregistered_via_manager",
                tool_name=tool_name,
            )

        return result

    def export_for_llm(
        self,
        category: Optional[ToolCategory] = None,
    ) -> List[Dict[str, Any]]:
        """
        Export tools in LLM-friendly format (OpenAI function calling).

        Args:
            category: Optional category filter

        Returns:
            List of function definitions
        """
        return self.registry.export_openai_functions(category=category)


# Global tool manager instance
_global_tool_manager: Optional[ToolManager] = None


def get_tool_manager() -> ToolManager:
    """Get the global tool manager instance."""
    global _global_tool_manager
    if _global_tool_manager is None:
        _global_tool_manager = ToolManager()
    return _global_tool_manager
