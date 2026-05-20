"""
HCMA Quote Search Agent — Hosted Agent (Responses Protocol)
Dataverse ツール呼び出しを実装した見積検索エージェント。
"""

import asyncio
import json
import logging
import os
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential

from azure.ai.agentserver.responses import (
    CreateResponse,
    ResponseContext,
    ResponsesAgentServerHost,
    ResponsesServerOptions,
    TextResponse,
)
from azure.ai.agentserver.responses.models import (
    MessageContentInputTextContent,
    MessageContentOutputTextContent,
)

from tools.dataverse_tool import query_dataverse, DATAVERSE_FUNCTION_DEFINITIONS

logger = logging.getLogger(__name__)

# Initialize Foundry project client
_endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
if not _endpoint:
    raise EnvironmentError("FOUNDRY_PROJECT_ENDPOINT environment variable is not set.")

_model = os.environ.get("AZURE_AI_MODEL_DEPLOYMENT_NAME", "gpt-4o")

_credential = DefaultAzureCredential()
_project_client = AIProjectClient(endpoint=_endpoint, credential=_credential)
_responses_client = _project_client.get_openai_client().responses

# Load system prompt
_INSTRUCTIONS_PATH = Path(__file__).parent / "prompts" / "instructions.md"
_SYSTEM_PROMPT = _INSTRUCTIONS_PATH.read_text(encoding="utf-8")

# Tool definition for the model (Responses API format: flat, not nested under "function")
_TOOLS = [
    {
        "type": "function",
        **DATAVERSE_FUNCTION_DEFINITIONS[0],
    }
]

app = ResponsesAgentServerHost(
    options=ResponsesServerOptions(default_fetch_history_count=20),
)


def _build_input(current_input: str, history: list) -> list[dict]:
    """Build Responses API input from conversation history and current message."""
    input_items = []
    for item in history:
        if hasattr(item, "content") and item.content:
            for content in item.content:
                if isinstance(content, MessageContentOutputTextContent) and content.text:
                    input_items.append({"role": "assistant", "content": content.text})
                elif isinstance(content, MessageContentInputTextContent) and content.text:
                    input_items.append({"role": "user", "content": content.text})
    input_items.append({"role": "user", "content": current_input})
    return input_items


def _execute_tool_call(name: str, arguments: str) -> str:
    """Execute a tool call and return the result."""
    if name == "query_dataverse":
        args = json.loads(arguments)
        return query_dataverse(**args)
    return json.dumps({"error": f"Unknown tool: {name}"})


@app.response_handler
async def handler(
    request: CreateResponse,
    context: ResponseContext,
    _cancellation_signal: asyncio.Event,
):
    """Handle user input with tool calling support."""
    user_input = await context.get_input_text() or "Hello!"
    history = await context.get_history()

    logger.info("Processing request %s", context.response_id)

    input_items = _build_input(user_input, history)

    # First model call - may request tool calls
    response = await asyncio.get_running_loop().run_in_executor(
        None,
        lambda: _responses_client.create(
            model=_model,
            instructions=_SYSTEM_PROMPT,
            input=input_items,
            tools=_TOOLS,
            store=False,
        ),
    )

    # Handle tool calls in a loop (max 5 iterations to prevent infinite loops)
    for _ in range(5):
        tool_calls = [item for item in response.output if item.type == "function_call"]
        if not tool_calls:
            break

        # Execute tool calls and build follow-up input
        tool_results_input = list(input_items)
        for tc in response.output:
            if tc.type == "function_call":
                tool_results_input.append(tc.model_dump())
                result = await asyncio.get_running_loop().run_in_executor(
                    None,
                    lambda tc=tc: _execute_tool_call(tc.name, tc.arguments),
                )
                tool_results_input.append({
                    "type": "function_call_output",
                    "call_id": tc.call_id,
                    "output": result,
                })

        # Follow-up model call with tool results
        response = await asyncio.get_running_loop().run_in_executor(
            None,
            lambda: _responses_client.create(
                model=_model,
                instructions=_SYSTEM_PROMPT,
                input=tool_results_input,
                tools=_TOOLS,
                store=False,
            ),
        )

    return TextResponse(context, request, text=response.output_text)


app.run()
