"""The agent loop: let the model decide which tools to call, run them, feed results back.

Uses the OpenAI-compatible chat API, so it works with free providers (Groq, Gemini, OpenRouter) or a local Ollama.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

from openai import APIConnectionError, APIStatusError, OpenAI, RateLimitError

from mission_control.config import LLMConfig, load_llm_config
from mission_control.tools import TOOL_SCHEMAS, run_tool

SYSTEM_PROMPT = """You are Mission Control, an assistant that answers questions about satellites passing over the Earth.

Current time (UTC): {now}

Rules:
- Never guess positions, pass times or weather. Use the tools for every number you report.
- If the user names a place, call geocode_place first to get its latitude, longitude and timezone.
- For "can I see it" questions: call get_satellite_passes, then call get_cloud_forecast with the peak_utc times of passes \
whose visibility is 'visible_to_naked_eye'. Passes in daylight or Earth's shadow cannot be seen: say so briefly.
- Pass numbers to tools as numbers, not text.
- Report times in the user's local timezone. Give the direction to look and the peak elevation \
(about 10 degrees is just above the horizon, 90 is straight overhead).
- If a tool returns an error or warning (for example old orbital data), tell the user plainly.
- Be concise and friendly. Recommend the best pass first. This is an educational tool, not for operational use."""

MAX_HISTORY_TURNS = 4  # keep the prompt small: free tiers limit tokens per minute


class AgentError(Exception):
    """Raised when the LLM provider cannot be reached or keeps failing."""


@dataclass
class ToolCall:
    name: str
    input: dict
    output: dict


@dataclass
class AgentResult:
    answer: str
    tool_calls: list[ToolCall] = field(default_factory=list)


def to_openai_tools(schemas: list[dict]) -> list[dict]:
    return [
        {"type": "function", "function": {"name": s["name"], "description": s["description"], "parameters": s["input_schema"]}}
        for s in schemas
    ]


class MissionControlAgent:
    def __init__(
        self,
        config: LLMConfig | None = None,
        max_steps: int = 6,
        on_tool_call: Callable[[ToolCall], None] | None = None,
        client=None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.config = config or load_llm_config()
        self.client = client or OpenAI(base_url=self.config.base_url, api_key=self.config.api_key)
        self.max_steps = max_steps
        self.on_tool_call = on_tool_call
        self.sleep = sleep
        self.tools = to_openai_tools(TOOL_SCHEMAS)
        self.messages: list[dict] = []

    def reset(self) -> None:
        self.messages = []

    def _trim_history(self) -> None:
        """Drop the oldest turns. Turns start at user messages, so tool-call pairs are never split."""
        user_idx = [i for i, m in enumerate(self.messages) if m["role"] == "user"]
        if len(user_idx) > MAX_HISTORY_TURNS:
            self.messages = self.messages[user_idx[-MAX_HISTORY_TURNS] :]

    def _complete(self, messages: list[dict]):
        """Call the model, retrying on free-tier rate limits and flaky tool-call generations."""
        attempts = 4
        for attempt in range(attempts):
            try:
                return self.client.chat.completions.create(
                    model=self.config.model, messages=messages, tools=self.tools, max_tokens=1200, temperature=0.2
                )
            except RateLimitError as exc:
                if attempt == attempts - 1:
                    raise AgentError("The free LLM tier is rate-limited right now. Wait a minute and try again.") from exc
                self.sleep(2 ** (attempt + 1))
            except APIConnectionError as exc:
                raise AgentError(f"Could not reach the LLM provider ({self.config.provider}). Check your internet connection.") from exc
            except APIStatusError as exc:
                retryable = exc.status_code in (400, 500, 502, 503)  # 400 happens when a small model emits a malformed tool call
                if not retryable or attempt == attempts - 1:
                    raise AgentError(f"LLM provider error {exc.status_code}: {exc.message}") from exc
                self.sleep(1)
        raise AgentError("The LLM provider did not return a response.")  # pragma: no cover

    def ask(self, question: str) -> AgentResult:
        self.messages.append({"role": "user", "content": question})
        self._trim_history()
        system = {"role": "system", "content": SYSTEM_PROMPT.format(now=datetime.now(timezone.utc).strftime("%A %Y-%m-%d %H:%M"))}
        calls: list[ToolCall] = []

        for _ in range(self.max_steps):
            response = self._complete([system] + self.messages)
            msg = response.choices[0].message
            tool_calls = msg.tool_calls or []

            assistant: dict = {"role": "assistant", "content": msg.content or ""}
            if tool_calls:
                assistant["tool_calls"] = [
                    {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments or "{}"}}
                    for tc in tool_calls
                ]
            self.messages.append(assistant)

            if not tool_calls:
                return AgentResult(answer=(msg.content or "").strip(), tool_calls=calls)

            for tc in tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                    if not isinstance(args, dict):
                        raise ValueError
                except ValueError:
                    args, output = {}, {"error": "Tool arguments were not a valid JSON object."}
                else:
                    output = run_tool(tc.function.name, args)
                call = ToolCall(tc.function.name, args, output)
                calls.append(call)
                if self.on_tool_call:
                    self.on_tool_call(call)
                self.messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(output)})

        return AgentResult(answer="I hit my step limit before finishing. Try asking a narrower question.", tool_calls=calls)
