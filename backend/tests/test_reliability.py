"""Tests for model fallback, state-injected transits and recoverable tool errors.

None of these call the LLM, so they run offline and cost no API tokens.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from langchain_core.messages import AIMessage, ToolMessage

from langgraph.graph import END, START, StateGraph

from agent.llm import DEFAULT_FALLBACK_MODEL, DEFAULT_MODEL, model_chain
from agent.nodes import run_tools
from agent.state import AgentState

# ToolNode needs a graph runtime, so exercise the real tools node inside a
# one-node graph.
_builder = StateGraph(AgentState)
_builder.add_node("tools", run_tools)
_builder.add_edge(START, "tools")
_builder.add_edge("tools", END)
TOOLS_GRAPH = _builder.compile()

BIRTH_DETAILS = {
    "name": "Test User",
    "date": "1990-06-15",
    "time": "08:30",
    "place": "Delhi, India",
    "lat": 28.61,
    "lon": 77.21,
    "timezone": "Asia/Kolkata",
}


def _call_tool(name: str, args: dict, birth_details=None) -> ToolMessage:
    state = {
        "messages": [AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": "call_1"}])],
        "birth_details": birth_details,
        "natal_chart": None,
        "session_id": "test",
        "tool_calls_this_turn": 0,
        "intent": "transit",
    }
    result = TOOLS_GRAPH.invoke(state)
    tool_msgs = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert result["tool_calls_this_turn"] == 1
    return tool_msgs[0]


class TestModelChain:
    def test_default_chain(self, monkeypatch):
        monkeypatch.delenv("GROQ_MODEL", raising=False)
        monkeypatch.delenv("GROQ_FALLBACK_MODEL", raising=False)
        assert model_chain() == [DEFAULT_MODEL, DEFAULT_FALLBACK_MODEL]

    def test_stale_model_still_falls_back_to_default(self, monkeypatch):
        """A retired model left in GROQ_MODEL must not take the app down."""
        monkeypatch.setenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        monkeypatch.delenv("GROQ_FALLBACK_MODEL", raising=False)
        chain = model_chain()
        assert chain[0] == "llama-3.3-70b-versatile"
        assert DEFAULT_MODEL in chain and DEFAULT_FALLBACK_MODEL in chain

    def test_no_duplicates(self, monkeypatch):
        monkeypatch.setenv("GROQ_MODEL", DEFAULT_FALLBACK_MODEL)
        monkeypatch.setenv("GROQ_FALLBACK_MODEL", DEFAULT_FALLBACK_MODEL)
        chain = model_chain()
        assert len(chain) == len(set(chain))


class TestTransitsFromState:
    def test_transits_use_birth_details_from_state(self):
        """The model passes only a date; the natal chart comes from state."""
        msg = _call_tool("get_daily_transits", {"date": "2026-12-10"}, BIRTH_DETAILS)
        assert msg.status != "error", msg.content
        data = json.loads(msg.content)
        assert data["date"] == "2026-12-10"
        assert len(data["transiting_planets"]) == 10
        assert isinstance(data["aspects_to_natal"], list) and data["aspects_to_natal"]

    def test_date_defaults_to_today(self):
        msg = _call_tool("get_daily_transits", {}, BIRTH_DETAILS)
        assert msg.status != "error", msg.content
        assert json.loads(msg.content)["date"]

    def test_state_is_not_exposed_to_the_model(self):
        from agent.tools.daily_transits import get_daily_transits
        assert "state" not in get_daily_transits.tool_call_schema.model_json_schema()["properties"]


class TestToolErrorsAreRecoverable:
    def test_missing_birth_details_returns_error_message(self):
        """A tool failure becomes a ToolMessage the model can react to, not a crash."""
        msg = _call_tool("get_daily_transits", {"date": "2026-12-10"}, None)
        assert msg.status == "error"
        assert "birth details" in msg.content.lower()

    def test_bad_arguments_return_error_message(self):
        msg = _call_tool(
            "compute_birth_chart",
            {"date": "15/06/1990", "time": "08:30", "lat": 28.6, "lon": 77.2, "timezone": "Asia/Kolkata"},
            BIRTH_DETAILS,
        )
        assert msg.status == "error"

    def test_string_coordinates_are_coerced(self):
        """The model sometimes sends coordinates as strings; they must still work."""
        msg = _call_tool(
            "compute_birth_chart",
            {"date": "1990-06-15", "time": "08:30", "lat": "28.61", "lon": "77.21", "timezone": "Asia/Kolkata"},
            BIRTH_DETAILS,
        )
        assert msg.status != "error", msg.content


def test_geocoder_identifies_itself():
    """Nominatim returns 403 to placeholder user agents."""
    from agent.tools.geocode import USER_AGENT
    assert "example.com" not in USER_AGENT
