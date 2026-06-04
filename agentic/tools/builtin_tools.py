"""
Built-in tools for common operations.

Provides:
- Calculator tool
- Web search tool
- Text processing tools
- Data conversion tools
"""

import json
import math
import re
from datetime import datetime
from typing import Any, Dict
from urllib.parse import quote_plus

from agentic.tools.base_tool import (
    BaseTool,
    ParameterType,
    ToolCategory,
    ToolExecutionContext,
    ToolMetadata,
    ToolParameterDefinition,
    ToolPermission,
)


class CalculatorTool(BaseTool):
    """Tool for mathematical calculations."""

    def __init__(self):
        metadata = ToolMetadata(
            name="calculator",
            display_name="Calculator",
            description="Performs mathematical calculations including arithmetic, trigonometry, and more",
            category=ToolCategory.CALCULATION,
            tags=["math", "calculation", "arithmetic"],
        )
        super().__init__(metadata)

    def _setup_parameters(self) -> None:
        self.add_parameter(
            ToolParameterDefinition(
                name="expression",
                type=ParameterType.STRING,
                description="Mathematical expression to evaluate (e.g., '2 + 2', 'sin(pi/2)', 'sqrt(16)')",
                required=True,
            )
        )

    async def _execute(
        self,
        parameters: Dict[str, Any],
        context: ToolExecutionContext,
    ) -> Any:
        expression = parameters["expression"]

        # Safe math namespace
        safe_dict = {
            "__builtins__": {},
            "abs": abs,
            "round": round,
            "min": min,
            "max": max,
            "sum": sum,
            "pow": pow,
            # Math functions
            "sqrt": math.sqrt,
            "sin": math.sin,
            "cos": math.cos,
            "tan": math.tan,
            "asin": math.asin,
            "acos": math.acos,
            "atan": math.atan,
            "log": math.log,
            "log10": math.log10,
            "exp": math.exp,
            "ceil": math.ceil,
            "floor": math.floor,
            "pi": math.pi,
            "e": math.e,
        }

        try:
            result = eval(expression, safe_dict)
            return {
                "expression": expression,
                "result": result,
                "type": type(result).__name__,
            }
        except Exception as e:
            raise ValueError(f"Failed to evaluate expression: {str(e)}")


class WebSearchTool(BaseTool):
    """Tool for web search (simulation for demo)."""

    def __init__(self):
        metadata = ToolMetadata(
            name="web_search",
            display_name="Web Search",
            description="Search the web for information",
            category=ToolCategory.SEARCH,
            tags=["search", "web", "internet"],
            required_permissions=[ToolPermission.NETWORK],
            rate_limit_per_minute=10,
        )
        super().__init__(metadata)

    def _setup_parameters(self) -> None:
        self.add_parameter(
            ToolParameterDefinition(
                name="query",
                type=ParameterType.STRING,
                description="Search query",
                required=True,
                min_length=1,
                max_length=200,
            )
        )
        self.add_parameter(
            ToolParameterDefinition(
                name="max_results",
                type=ParameterType.INTEGER,
                description="Maximum number of results",
                required=False,
                default=5,
                min_value=1,
                max_value=20,
            )
        )

    async def _execute(
        self,
        parameters: Dict[str, Any],
        context: ToolExecutionContext,
    ) -> Any:
        query = parameters["query"]
        max_results = parameters.get("max_results", 5)

        # In a real implementation, this would call a search API
        # For demo, return simulated results
        encoded_query = quote_plus(query)

        return {
            "query": query,
            "search_url": f"https://www.google.com/search?q={encoded_query}",
            "results": [
                {
                    "title": f"Result {i+1} for {query}",
                    "url": f"https://example.com/result{i+1}",
                    "snippet": f"This is a simulated search result for '{query}'. In production, integrate with a real search API.",
                }
                for i in range(max_results)
            ],
            "note": "This is a simulated response. Integrate with Google Custom Search API, Bing API, or similar for real results.",
        }


class TextAnalysisTool(BaseTool):
    """Tool for analyzing text."""

    def __init__(self):
        metadata = ToolMetadata(
            name="text_analysis",
            display_name="Text Analysis",
            description="Analyze text for word count, character count, sentiment, and more",
            category=ToolCategory.DATA_PROCESSING,
            tags=["text", "analysis", "nlp"],
        )
        super().__init__(metadata)

    def _setup_parameters(self) -> None:
        self.add_parameter(
            ToolParameterDefinition(
                name="text",
                type=ParameterType.STRING,
                description="Text to analyze",
                required=True,
            )
        )
        self.add_parameter(
            ToolParameterDefinition(
                name="operations",
                type=ParameterType.ARRAY,
                description="Analysis operations to perform",
                required=False,
                default=["word_count", "char_count", "sentences"],
            )
        )

    async def _execute(
        self,
        parameters: Dict[str, Any],
        context: ToolExecutionContext,
    ) -> Any:
        text = parameters["text"]
        operations = parameters.get(
            "operations", ["word_count", "char_count", "sentences"]
        )

        result = {}

        if "word_count" in operations:
            words = text.split()
            result["word_count"] = len(words)

        if "char_count" in operations:
            result["char_count"] = len(text)
            result["char_count_no_spaces"] = len(text.replace(" ", ""))

        if "sentences" in operations:
            sentences = re.split(r'[.!?]+', text)
            sentences = [s.strip() for s in sentences if s.strip()]
            result["sentence_count"] = len(sentences)

        if "avg_word_length" in operations:
            words = text.split()
            if words:
                avg_length = sum(len(word) for word in words) / len(words)
                result["avg_word_length"] = round(avg_length, 2)

        if "unique_words" in operations:
            words = text.lower().split()
            result["unique_word_count"] = len(set(words))

        return result


class JSONValidatorTool(BaseTool):
    """Tool for validating and formatting JSON."""

    def __init__(self):
        metadata = ToolMetadata(
            name="json_validator",
            display_name="JSON Validator",
            description="Validate and format JSON data",
            category=ToolCategory.DATA_PROCESSING,
            tags=["json", "validation", "formatting"],
        )
        super().__init__(metadata)

    def _setup_parameters(self) -> None:
        self.add_parameter(
            ToolParameterDefinition(
                name="json_string",
                type=ParameterType.STRING,
                description="JSON string to validate",
                required=True,
            )
        )
        self.add_parameter(
            ToolParameterDefinition(
                name="format",
                type=ParameterType.BOOLEAN,
                description="Whether to format the JSON with indentation",
                required=False,
                default=True,
            )
        )

    async def _execute(
        self,
        parameters: Dict[str, Any],
        context: ToolExecutionContext,
    ) -> Any:
        json_string = parameters["json_string"]
        should_format = parameters.get("format", True)

        try:
            # Parse JSON
            parsed = json.loads(json_string)

            # Format if requested
            formatted = None
            if should_format:
                formatted = json.dumps(parsed, indent=2, sort_keys=True)

            return {
                "valid": True,
                "parsed": parsed,
                "formatted": formatted,
                "type": type(parsed).__name__,
            }

        except json.JSONDecodeError as e:
            return {
                "valid": False,
                "error": str(e),
                "line": e.lineno,
                "column": e.colno,
            }


class DateTimeTool(BaseTool):
    """Tool for date/time operations."""

    def __init__(self):
        metadata = ToolMetadata(
            name="datetime_tool",
            display_name="Date/Time Tool",
            description="Perform date and time operations, conversions, and formatting",
            category=ToolCategory.CALCULATION,
            tags=["datetime", "time", "date", "timestamp"],
        )
        super().__init__(metadata)

    def _setup_parameters(self) -> None:
        self.add_parameter(
            ToolParameterDefinition(
                name="operation",
                type=ParameterType.STRING,
                description="Operation to perform",
                required=True,
                enum=["current", "parse", "format", "timestamp", "diff"],
            )
        )
        self.add_parameter(
            ToolParameterDefinition(
                name="date_string",
                type=ParameterType.STRING,
                description="Date string for parsing/formatting",
                required=False,
            )
        )
        self.add_parameter(
            ToolParameterDefinition(
                name="format_string",
                type=ParameterType.STRING,
                description="Format string for output",
                required=False,
                default="%Y-%m-%d %H:%M:%S",
            )
        )

    async def _execute(
        self,
        parameters: Dict[str, Any],
        context: ToolExecutionContext,
    ) -> Any:
        operation = parameters["operation"]

        if operation == "current":
            now = datetime.utcnow()
            return {
                "datetime": now.isoformat(),
                "timestamp": now.timestamp(),
                "date": now.date().isoformat(),
                "time": now.time().isoformat(),
            }

        elif operation == "timestamp":
            now = datetime.utcnow()
            return {
                "unix_timestamp": int(now.timestamp()),
                "unix_timestamp_ms": int(now.timestamp() * 1000),
            }

        elif operation == "format":
            date_string = parameters.get("date_string")
            format_string = parameters.get("format_string", "%Y-%m-%d %H:%M:%S")

            if not date_string:
                dt = datetime.utcnow()
            else:
                # Try to parse ISO format
                dt = datetime.fromisoformat(date_string.replace("Z", "+00:00"))

            return {
                "formatted": dt.strftime(format_string),
                "iso": dt.isoformat(),
            }

        else:
            return {"error": f"Operation '{operation}' not fully implemented in demo"}


class StringTransformTool(BaseTool):
    """Tool for string transformations."""

    def __init__(self):
        metadata = ToolMetadata(
            name="string_transform",
            display_name="String Transform",
            description="Transform strings (uppercase, lowercase, reverse, etc.)",
            category=ToolCategory.DATA_PROCESSING,
            tags=["string", "transform", "text"],
        )
        super().__init__(metadata)

    def _setup_parameters(self) -> None:
        self.add_parameter(
            ToolParameterDefinition(
                name="text",
                type=ParameterType.STRING,
                description="Text to transform",
                required=True,
            )
        )
        self.add_parameter(
            ToolParameterDefinition(
                name="operation",
                type=ParameterType.STRING,
                description="Transformation to apply",
                required=True,
                enum=[
                    "uppercase",
                    "lowercase",
                    "title",
                    "reverse",
                    "remove_whitespace",
                    "trim",
                ],
            )
        )

    async def _execute(
        self,
        parameters: Dict[str, Any],
        context: ToolExecutionContext,
    ) -> Any:
        text = parameters["text"]
        operation = parameters["operation"]

        transformations = {
            "uppercase": text.upper(),
            "lowercase": text.lower(),
            "title": text.title(),
            "reverse": text[::-1],
            "remove_whitespace": "".join(text.split()),
            "trim": text.strip(),
        }

        result = transformations.get(operation, text)

        return {
            "original": text,
            "operation": operation,
            "result": result,
        }


def get_builtin_tools() -> list[BaseTool]:
    """Get all built-in tools."""
    return [
        CalculatorTool(),
        WebSearchTool(),
        TextAnalysisTool(),
        JSONValidatorTool(),
        DateTimeTool(),
        StringTransformTool(),
    ]
