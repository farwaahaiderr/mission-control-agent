"""Agent-loop tests with a scripted fake model: no API key, no network."""
import json
from types import SimpleNamespace as NS

import pytest
from openai import RateLimitError

from mission_control import agent as agent_module
from mission_control.agent import AgentError, MissionControlAgent, to_openai_tools
from mission_control.config import LLMConfig
from mission_control.tools import TOOL_SCHEMAS

CONFIG = LLMConfig("groq", "http://example.invalid", "key", "test-model")


class FakeClient:
    """Mimics client.chat.completions.create, replaying scripted responses (or raising scripted exceptions)."""

    def __init__(self, scripted):
        self.scripted = list(scripted)
        self.calls = []
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})  # snapshot: the agent keeps mutating its list
        item = self.scripted.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def reply(content=None, tool_calls=None):
    return NS(choices=[NS(message=NS(content=content, tool_calls=tool_calls))])


def tool_call(id_, name, arguments):
    return NS(id=id_, function=NS(name=name, arguments=arguments if isinstance(arguments, str) else json.dumps(arguments)))


def make_agent(scripted, **kw):
    return MissionControlAgent(config=CONFIG, client=FakeClient(scripted), sleep=lambda s: None, **kw)


def test_schemas_convert_to_openai_format():
    tools = to_openai_tools(TOOL_SCHEMAS)
    assert len(tools) == len(TOOL_SCHEMAS)
    assert tools[0]["type"] == "function" and "parameters" in tools[0]["function"]


def test_agent_runs_tool_then_answers(monkeypatch):
    monkeypatch.setattr(agent_module, "run_tool", lambda name, args: {"latitude": 25.4, "longitude": 81.8})
    agent = make_agent(
        [reply(tool_calls=[tool_call("t1", "geocode_place", {"place": "Prayagraj"})]), reply("Prayagraj is at 25.4N, 81.8E.")]
    )
    seen = []
    agent.on_tool_call = seen.append
    result = agent.ask("Where is Prayagraj?")

    assert result.answer == "Prayagraj is at 25.4N, 81.8E."
    assert [c.name for c in result.tool_calls] == ["geocode_place"] == [c.name for c in seen]
    second_request = agent.client.calls[1]["messages"]
    assert second_request[-1]["role"] == "tool" and second_request[-1]["tool_call_id"] == "t1"
    assert second_request[-2]["tool_calls"][0]["function"]["name"] == "geocode_place"


def test_invalid_tool_arguments_become_an_error_result():
    agent = make_agent([reply(tool_calls=[tool_call("t1", "geocode_place", "{not json")]), reply("Sorry.")])
    result = agent.ask("hi")
    assert "error" in result.tool_calls[0].output


def test_agent_stops_at_step_limit(monkeypatch):
    monkeypatch.setattr(agent_module, "run_tool", lambda name, args: {"ok": True})
    looping = [reply(tool_calls=[tool_call(f"t{i}", "geocode_place", {"place": "x"})]) for i in range(10)]
    result = make_agent(looping, max_steps=3).ask("loop")
    assert "step limit" in result.answer and len(result.tool_calls) == 3


class FakeRateLimit(RateLimitError):
    """A RateLimitError that skips the real constructor, so the test does not depend on openai's HTTP internals."""

    def __init__(self):
        Exception.__init__(self, "slow down")
        self.status_code = 429


def _rate_limit():
    return FakeRateLimit()


def test_rate_limit_is_retried():
    agent = make_agent([_rate_limit(), reply("ok now")])
    assert agent.ask("hi").answer == "ok now"


def test_persistent_rate_limit_gives_friendly_error():
    agent = make_agent([_rate_limit()] * 4)
    with pytest.raises(AgentError, match="rate-limited"):
        agent.ask("hi")


def test_history_is_trimmed_without_splitting_turns():
    agent = make_agent([])
    for i in range(6):
        agent.messages += [
            {"role": "user", "content": f"q{i}"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": f"t{i}", "type": "function", "function": {"name": "x", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": f"t{i}", "content": "{}"},
            {"role": "assistant", "content": "a"},
        ]
    agent._trim_history()
    assert agent.messages[0]["role"] == "user" and agent.messages[0]["content"] == "q2"
    assert sum(m["role"] == "user" for m in agent.messages) == 4
