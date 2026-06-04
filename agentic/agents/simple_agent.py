"""
Simple agent implementation example.

Demonstrates how to create an agent using the framework.
"""

from typing import Any, Dict

from langgraph.graph import StateGraph

from agentic.core.base_agent import AgentConfig, BaseAgent
from agentic.core.types import AgentCapability
from agentic.observability.logger import AgenticLogger
from agentic.observability.metrics import get_metrics


class SimpleAgentState(Dict[str, Any]):
    """State for simple agent."""

    pass


class SimpleAgent(BaseAgent):
    """
    A simple agent that processes tasks.

    This is a minimal example showing how to extend BaseAgent.
    """

    def __init__(self, config: AgentConfig):
        super().__init__(config)
        self.logger = AgenticLogger(__name__)
        self.metrics = get_metrics()

    async def _build_state_graph(self) -> StateGraph:
        """Build the LangGraph state machine."""
        # Create state graph
        workflow = StateGraph(SimpleAgentState)

        # Define nodes
        workflow.add_node("process", self._process_node)
        workflow.add_node("complete", self._complete_node)

        # Define edges
        workflow.set_entry_point("process")
        workflow.add_edge("process", "complete")

        return workflow.compile()

    async def _process_node(self, state: SimpleAgentState) -> SimpleAgentState:
        """Process the input."""
        self.logger.info("processing_node", agent_id=self.agent_id)

        # Process the input
        input_data = state.get("input", {})
        result = f"Processed: {input_data}"

        state["result"] = result
        return state

    async def _complete_node(self, state: SimpleAgentState) -> SimpleAgentState:
        """Complete the task."""
        self.logger.info("complete_node", agent_id=self.agent_id)
        state["status"] = "completed"
        return state

    async def process(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Process input and return output."""
        # Create initial state
        initial_state = SimpleAgentState(input=input_data)

        # Run the graph
        final_state = await self._state_graph.ainvoke(initial_state)

        return {"result": final_state.get("result"), "status": final_state.get("status")}

    async def _handle_message(self, message: Dict[str, Any]) -> None:
        """Handle incoming A2A messages."""
        self.logger.info(
            "message_received",
            agent_id=self.agent_id,
            message_type=message.get("message_type"),
        )

        # Process message payload
        payload = message.get("payload", {})
        result = await self.process(payload)

        # Send response if needed
        # This would use the A2A protocol to send back a response
        self.logger.info("message_processed", agent_id=self.agent_id, result=result)
