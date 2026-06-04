"""
Example demonstrating the tool system.

Shows:
- Tool registration and discovery
- Tool execution with validation
- Permission management
- Sandboxed code execution
- Tool chaining
- Parallel tool execution
- Tool recommendations
"""

import asyncio
from uuid import uuid4

from agentic.tools.base_tool import ToolExecutionContext, ToolPermission
from agentic.tools.builtin_tools import get_builtin_tools
from agentic.tools.tool_manager import get_tool_manager
from agentic.tools.tool_registry import get_tool_registry
from agentic.tools.sandbox import Sandbox, SandboxConfig
from agentic.observability.logger import AgenticLogger


async def example_register_and_discover():
    """Example of registering and discovering tools."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="register_and_discover")

    registry = get_tool_registry()

    # Register built-in tools
    builtin_tools = get_builtin_tools()
    for tool in builtin_tools:
        await registry.register(tool)
        logger.info("tool_registered", tool_name=tool.metadata.name)

    # List all tools
    all_tools = registry.list_tools()
    logger.info("total_tools_registered", count=len(all_tools))

    # List by category
    from agentic.tools.base_tool import ToolCategory

    calc_tools = registry.get_tools_by_category(ToolCategory.CALCULATION)
    logger.info("calculation_tools", count=len(calc_tools))

    # Search tools
    search_results = registry.search_tools("text")
    logger.info("search_results", query="text", count=len(search_results))

    # Get statistics
    stats = registry.get_statistics()
    logger.info("registry_statistics", stats=stats)


async def example_tool_execution():
    """Example of executing tools."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="tool_execution")

    manager = get_tool_manager()
    agent_id = uuid4()

    # Create execution context
    context = ToolExecutionContext(
        agent_id=agent_id,
        permissions=[
            ToolPermission.READ,
            ToolPermission.EXECUTE,
        ],
    )

    # Execute calculator
    calc_result = await manager.execute_tool(
        tool_name="calculator",
        parameters={"expression": "sqrt(16) + 2 * 3"},
        agent_id=agent_id,
        permissions=context.permissions,
    )

    logger.info(
        "calculator_result",
        success=calc_result.success,
        output=calc_result.output,
        duration_ms=calc_result.duration_ms,
    )

    # Execute text analysis
    text_result = await manager.execute_tool(
        tool_name="text_analysis",
        parameters={
            "text": "This is a sample text for analysis. It has multiple sentences!",
            "operations": ["word_count", "char_count", "sentences", "unique_words"],
        },
        agent_id=agent_id,
        permissions=context.permissions,
    )

    logger.info(
        "text_analysis_result",
        success=text_result.success,
        output=text_result.output,
    )

    # Execute JSON validator
    json_result = await manager.execute_tool(
        tool_name="json_validator",
        parameters={
            "json_string": '{"name": "Alice", "age": 30, "city": "NYC"}',
            "format": True,
        },
        agent_id=agent_id,
        permissions=context.permissions,
    )

    logger.info(
        "json_validator_result",
        success=json_result.success,
        valid=json_result.output.get("valid") if json_result.success else None,
    )


async def example_permission_checking():
    """Example of permission-based tool execution."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="permission_checking")

    manager = get_tool_manager()
    agent_id = uuid4()

    # Try to execute web search WITHOUT network permission
    result_no_permission = await manager.execute_tool(
        tool_name="web_search",
        parameters={"query": "artificial intelligence"},
        agent_id=agent_id,
        permissions=[ToolPermission.READ],  # Missing NETWORK permission
    )

    logger.info(
        "without_permission",
        success=result_no_permission.success,
        status=result_no_permission.status.value,
        error=result_no_permission.error,
    )

    # Try with proper permissions
    result_with_permission = await manager.execute_tool(
        tool_name="web_search",
        parameters={"query": "artificial intelligence", "max_results": 3},
        agent_id=agent_id,
        permissions=[ToolPermission.READ, ToolPermission.NETWORK],
    )

    logger.info(
        "with_permission",
        success=result_with_permission.success,
        result_count=len(result_with_permission.output.get("results", []))
        if result_with_permission.success
        else 0,
    )


async def example_parallel_execution():
    """Example of executing multiple tools in parallel."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="parallel_execution")

    manager = get_tool_manager()
    agent_id = uuid4()

    # Execute multiple tools in parallel
    tool_calls = [
        {
            "name": "calculator",
            "parameters": {"expression": "10 * 5 + 3"},
        },
        {
            "name": "datetime_tool",
            "parameters": {"operation": "current"},
        },
        {
            "name": "string_transform",
            "parameters": {
                "text": "hello world",
                "operation": "uppercase",
            },
        },
        {
            "name": "text_analysis",
            "parameters": {
                "text": "Quick parallel execution test",
                "operations": ["word_count", "char_count"],
            },
        },
    ]

    results = await manager.execute_tools_parallel(
        tool_calls=tool_calls,
        agent_id=agent_id,
        permissions=[ToolPermission.READ, ToolPermission.EXECUTE],
    )

    for i, result in enumerate(results):
        logger.info(
            "parallel_result",
            index=i,
            tool=tool_calls[i]["name"],
            success=result.success,
            duration_ms=result.duration_ms,
        )


async def example_tool_chaining():
    """Example of chaining tools together."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="tool_chaining")

    manager = get_tool_manager()
    agent_id = uuid4()

    # Chain: generate text -> analyze it
    tool_chain = [
        {
            "name": "datetime_tool",
            "parameters": {"operation": "current"},
        },
        # Note: In a real scenario, you'd use $output.datetime_tool syntax
        # For this demo, we'll analyze a fixed text
        {
            "name": "text_analysis",
            "parameters": {
                "text": "The quick brown fox jumps over the lazy dog",
                "operations": ["word_count", "char_count", "unique_words"],
            },
        },
    ]

    results = await manager.execute_tool_chain(
        tool_chain=tool_chain,
        agent_id=agent_id,
        permissions=[ToolPermission.READ, ToolPermission.EXECUTE],
    )

    for i, result in enumerate(results):
        logger.info(
            "chain_step",
            step=i,
            tool=tool_chain[i]["name"],
            success=result.success,
            output=result.output if result.success else result.error,
        )


async def example_sandboxed_execution():
    """Example of sandboxed code execution."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="sandboxed_execution")

    # Create sandbox with configuration
    config = SandboxConfig(
        timeout_seconds=5,
        max_memory_mb=128,
        allow_network=False,
        allow_file_io=False,
        allowed_imports={"math", "json", "datetime"},
    )

    sandbox = Sandbox(config)

    # Execute safe code
    safe_code = """
import math

result = math.sqrt(144) + math.pi
"""

    safe_result = await sandbox.execute_code(safe_code)
    logger.info(
        "safe_code_execution",
        success=safe_result.success,
        output=safe_result.output,
        execution_time_ms=safe_result.execution_time_ms,
    )

    # Try to execute dangerous code (should be blocked)
    dangerous_code = """
import os
result = os.system("ls")
"""

    dangerous_result = await sandbox.execute_code(dangerous_code)
    logger.info(
        "dangerous_code_execution",
        success=dangerous_result.success,
        error=dangerous_result.error,
    )

    # Execute function
    func_code = """
def fibonacci(n):
    if n <= 1:
        return n
    return fibonacci(n-1) + fibonacci(n-2)
"""

    func_result = await sandbox.execute_function(
        func_code=func_code,
        func_name="fibonacci",
        args=[10],
        kwargs={},
    )

    logger.info(
        "function_execution",
        success=func_result.success,
        output=func_result.output,
    )


async def example_tool_discovery_and_recommendation():
    """Example of tool discovery and recommendation."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="tool_discovery_and_recommendation")

    manager = get_tool_manager()
    agent_id = uuid4()

    # Execute some tools to build history
    await manager.execute_tool(
        tool_name="calculator",
        parameters={"expression": "5 + 5"},
        agent_id=agent_id,
        permissions=[ToolPermission.EXECUTE],
    )

    await manager.execute_tool(
        tool_name="text_analysis",
        parameters={"text": "Sample text", "operations": ["word_count"]},
        agent_id=agent_id,
        permissions=[ToolPermission.READ],
    )

    # Search for tools
    math_tools = manager.search_tools("math")
    logger.info("math_tools_search", count=len(math_tools))

    # Get tool info
    calc_info = manager.get_tool_info("calculator")
    logger.info("calculator_info", info=calc_info)

    # Get recommendations for a task
    recommendations = manager.recommend_tools(
        agent_id=agent_id,
        task_description="I need to analyze some text and count words",
        max_recommendations=3,
    )

    logger.info(
        "tool_recommendations",
        count=len(recommendations),
        tools=[t.metadata.name for t in recommendations],
    )

    # Get execution statistics
    stats = manager.get_statistics(agent_id=agent_id)
    logger.info("execution_statistics", stats=stats)


async def example_export_for_llm():
    """Example of exporting tools for LLM function calling."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="export_for_llm")

    manager = get_tool_manager()

    # Export all tools as OpenAI function definitions
    function_defs = manager.export_for_llm()

    logger.info("exported_functions", count=len(function_defs))

    # Show one example
    if function_defs:
        logger.info("example_function_definition", function=function_defs[0])

    # Export only calculation tools
    from agentic.tools.base_tool import ToolCategory

    calc_functions = manager.export_for_llm(category=ToolCategory.CALCULATION)
    logger.info("calculation_functions", count=len(calc_functions))


async def main():
    """Run all tool system examples."""
    # First register tools
    await example_register_and_discover()
    print("\n" + "=" * 60 + "\n")

    await example_tool_execution()
    print("\n" + "=" * 60 + "\n")

    await example_permission_checking()
    print("\n" + "=" * 60 + "\n")

    await example_parallel_execution()
    print("\n" + "=" * 60 + "\n")

    await example_tool_chaining()
    print("\n" + "=" * 60 + "\n")

    await example_sandboxed_execution()
    print("\n" + "=" * 60 + "\n")

    await example_tool_discovery_and_recommendation()
    print("\n" + "=" * 60 + "\n")

    await example_export_for_llm()


if __name__ == "__main__":
    asyncio.run(main())
