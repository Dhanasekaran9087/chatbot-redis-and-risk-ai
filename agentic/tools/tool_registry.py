"""
Tool registry for managing and discovering tools.

Provides:
- Tool registration and discovery
- Tool validation and versioning
- Category-based organization
- Permission checking
- Tool search and filtering
"""

import asyncio
from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional, Set, Type
from uuid import UUID

from agentic.observability.logger import AgenticLogger
from agentic.tools.base_tool import (
    BaseTool,
    ToolCategory,
    ToolExecutionContext,
    ToolExecutionResult,
    ToolMetadata,
    ToolPermission,
)


class ToolRegistrationError(Exception):
    """Raised when tool registration fails."""

    pass


class ToolNotFoundError(Exception):
    """Raised when tool is not found."""

    pass


class ToolRegistry:
    """
    Central registry for managing tools.

    Features:
    - Register and unregister tools
    - Discover tools by category, tags, permissions
    - Validate tool compatibility
    - Tool versioning
    - Usage tracking
    """

    def __init__(self):
        self.logger = AgenticLogger(__name__)

        # Tool storage
        self._tools: Dict[str, BaseTool] = {}
        self._tool_versions: Dict[str, List[str]] = defaultdict(list)

        # Indexes for fast lookup
        self._by_category: Dict[ToolCategory, Set[str]] = defaultdict(set)
        self._by_tag: Dict[str, Set[str]] = defaultdict(set)
        self._by_permission: Dict[ToolPermission, Set[str]] = defaultdict(set)

        # Usage tracking
        self._usage_count: Dict[str, int] = defaultdict(int)
        self._last_used: Dict[str, datetime] = {}

        # Rate limiting
        self._rate_limit_windows: Dict[str, List[datetime]] = defaultdict(list)

        self._lock = asyncio.Lock()

    async def register(
        self,
        tool: BaseTool,
        replace: bool = False,
    ) -> None:
        """
        Register a tool.

        Args:
            tool: Tool to register
            replace: Whether to replace existing tool

        Raises:
            ToolRegistrationError: If registration fails
        """
        async with self._lock:
            tool_name = tool.metadata.name

            # Check if tool already exists
            if tool_name in self._tools and not replace:
                raise ToolRegistrationError(
                    f"Tool '{tool_name}' already registered. Use replace=True to override."
                )

            # Validate tool
            self._validate_tool(tool)

            # Remove old tool if replacing
            if tool_name in self._tools:
                await self._unregister_internal(tool_name)

            # Register tool
            self._tools[tool_name] = tool

            # Track version
            version = tool.metadata.version
            if version not in self._tool_versions[tool_name]:
                self._tool_versions[tool_name].append(version)
                self._tool_versions[tool_name].sort()

            # Update indexes
            self._by_category[tool.metadata.category].add(tool_name)

            for tag in tool.metadata.tags:
                self._by_tag[tag].add(tool_name)

            for perm in tool.metadata.required_permissions:
                self._by_permission[perm].add(tool_name)

            self.logger.info(
                "tool_registered",
                tool_name=tool_name,
                category=tool.metadata.category.value,
                version=version,
            )

    async def unregister(self, tool_name: str) -> bool:
        """
        Unregister a tool.

        Args:
            tool_name: Name of tool to unregister

        Returns:
            True if unregistered, False if not found
        """
        async with self._lock:
            return await self._unregister_internal(tool_name)

    async def _unregister_internal(self, tool_name: str) -> bool:
        """Internal unregister without lock."""
        if tool_name not in self._tools:
            return False

        tool = self._tools[tool_name]

        # Remove from indexes
        self._by_category[tool.metadata.category].discard(tool_name)

        for tag in tool.metadata.tags:
            self._by_tag[tag].discard(tool_name)

        for perm in tool.metadata.required_permissions:
            self._by_permission[perm].discard(tool_name)

        # Remove tool
        del self._tools[tool_name]

        self.logger.info("tool_unregistered", tool_name=tool_name)
        return True

    def get_tool(self, tool_name: str) -> Optional[BaseTool]:
        """
        Get a tool by name.

        Args:
            tool_name: Tool name

        Returns:
            Tool if found, None otherwise
        """
        return self._tools.get(tool_name)

    def has_tool(self, tool_name: str) -> bool:
        """Check if tool is registered."""
        return tool_name in self._tools

    def list_tools(
        self,
        category: Optional[ToolCategory] = None,
        tags: Optional[List[str]] = None,
        required_permissions: Optional[List[ToolPermission]] = None,
        exclude_dangerous: bool = False,
    ) -> List[BaseTool]:
        """
        List tools with optional filtering.

        Args:
            category: Filter by category
            tags: Filter by tags (AND logic)
            required_permissions: Filter by required permissions
            exclude_dangerous: Exclude dangerous tools

        Returns:
            List of matching tools
        """
        tools = list(self._tools.values())

        # Filter by category
        if category:
            tools = [t for t in tools if t.metadata.category == category]

        # Filter by tags
        if tags:
            tools = [
                t for t in tools if all(tag in t.metadata.tags for tag in tags)
            ]

        # Filter by permissions
        if required_permissions:
            tools = [
                t
                for t in tools
                if all(
                    perm in t.metadata.required_permissions
                    for perm in required_permissions
                )
            ]

        # Exclude dangerous
        if exclude_dangerous:
            tools = [t for t in tools if not t.metadata.is_dangerous]

        return tools

    def search_tools(
        self,
        query: str,
        category: Optional[ToolCategory] = None,
        max_results: int = 10,
    ) -> List[BaseTool]:
        """
        Search tools by name, description, or tags.

        Args:
            query: Search query
            category: Optional category filter
            max_results: Maximum results to return

        Returns:
            List of matching tools
        """
        query_lower = query.lower()
        matches = []

        tools = self.list_tools(category=category)

        for tool in tools:
            score = 0

            # Match name (highest weight)
            if query_lower in tool.metadata.name.lower():
                score += 10

            # Match display name
            if query_lower in tool.metadata.display_name.lower():
                score += 8

            # Match description
            if query_lower in tool.metadata.description.lower():
                score += 5

            # Match tags
            for tag in tool.metadata.tags:
                if query_lower in tag.lower():
                    score += 3

            if score > 0:
                matches.append((score, tool))

        # Sort by score
        matches.sort(key=lambda x: x[0], reverse=True)

        return [tool for _, tool in matches[:max_results]]

    def get_tools_by_category(self, category: ToolCategory) -> List[BaseTool]:
        """Get all tools in a category."""
        tool_names = self._by_category.get(category, set())
        return [self._tools[name] for name in tool_names]

    def get_tools_by_tag(self, tag: str) -> List[BaseTool]:
        """Get all tools with a specific tag."""
        tool_names = self._by_tag.get(tag, set())
        return [self._tools[name] for name in tool_names]

    def check_permissions(
        self,
        tool_name: str,
        context: ToolExecutionContext,
    ) -> bool:
        """
        Check if context has required permissions for tool.

        Args:
            tool_name: Tool name
            context: Execution context

        Returns:
            True if all permissions available
        """
        tool = self.get_tool(tool_name)
        if not tool:
            return False

        for required_perm in tool.metadata.required_permissions:
            if required_perm not in context.permissions:
                return False

        return True

    async def execute_tool(
        self,
        tool_name: str,
        parameters: Dict[str, any],
        context: ToolExecutionContext,
    ) -> ToolExecutionResult:
        """
        Execute a tool with rate limiting and tracking.

        Args:
            tool_name: Tool name
            parameters: Tool parameters
            context: Execution context

        Returns:
            Execution result

        Raises:
            ToolNotFoundError: If tool not found
        """
        tool = self.get_tool(tool_name)
        if not tool:
            raise ToolNotFoundError(f"Tool '{tool_name}' not found")

        # Check rate limiting
        if not await self._check_rate_limit(tool):
            from agentic.tools.base_tool import ToolExecutionStatus

            return ToolExecutionResult(
                tool_name=tool_name,
                status=ToolExecutionStatus.RATE_LIMITED,
                error="Rate limit exceeded",
                started_at=datetime.utcnow(),
                completed_at=datetime.utcnow(),
                duration_ms=0,
            )

        # Execute tool
        result = await tool.execute(parameters, context)

        # Update tracking
        self._usage_count[tool_name] += 1
        self._last_used[tool_name] = datetime.utcnow()

        return result

    async def _check_rate_limit(self, tool: BaseTool) -> bool:
        """Check if tool is rate limited."""
        if not tool.metadata.rate_limit_per_minute:
            return True

        tool_name = tool.metadata.name
        now = datetime.utcnow()

        # Clean old entries (older than 1 minute)
        cutoff = now.timestamp() - 60
        self._rate_limit_windows[tool_name] = [
            ts
            for ts in self._rate_limit_windows[tool_name]
            if ts.timestamp() > cutoff
        ]

        # Check if under limit
        if len(self._rate_limit_windows[tool_name]) >= tool.metadata.rate_limit_per_minute:
            return False

        # Add current execution
        self._rate_limit_windows[tool_name].append(now)
        return True

    def _validate_tool(self, tool: BaseTool) -> None:
        """
        Validate tool before registration.

        Args:
            tool: Tool to validate

        Raises:
            ToolRegistrationError: If validation fails
        """
        # Check required metadata
        if not tool.metadata.name:
            raise ToolRegistrationError("Tool must have a name")

        if not tool.metadata.description:
            raise ToolRegistrationError("Tool must have a description")

        # Validate name format (alphanumeric, underscores, hyphens)
        if not tool.metadata.name.replace("_", "").replace("-", "").isalnum():
            raise ToolRegistrationError(
                "Tool name must contain only alphanumeric characters, underscores, and hyphens"
            )

        # Check parameters
        if not tool.get_parameters():
            self.logger.warning(
                "tool_has_no_parameters",
                tool_name=tool.metadata.name,
            )

    def get_statistics(self) -> Dict[str, any]:
        """Get registry statistics."""
        total_tools = len(self._tools)

        category_counts = {
            category.value: len(tools)
            for category, tools in self._by_category.items()
        }

        most_used = sorted(
            self._usage_count.items(),
            key=lambda x: x[1],
            reverse=True,
        )[:5]

        return {
            "total_tools": total_tools,
            "by_category": category_counts,
            "total_executions": sum(self._usage_count.values()),
            "most_used_tools": [
                {"name": name, "count": count} for name, count in most_used
            ],
            "unique_tags": len(self._by_tag),
        }

    def export_openai_functions(
        self,
        category: Optional[ToolCategory] = None,
    ) -> List[Dict[str, any]]:
        """
        Export tools as OpenAI function definitions.

        Args:
            category: Optional category filter

        Returns:
            List of function definitions
        """
        tools = self.list_tools(category=category)
        return [tool.to_openai_function() for tool in tools]


# Global tool registry instance
_global_tool_registry: Optional[ToolRegistry] = None


def get_tool_registry() -> ToolRegistry:
    """Get the global tool registry instance."""
    global _global_tool_registry
    if _global_tool_registry is None:
        _global_tool_registry = ToolRegistry()
    return _global_tool_registry
