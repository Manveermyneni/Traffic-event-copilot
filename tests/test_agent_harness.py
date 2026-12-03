"""Tests for the 18-tool Domain-Specific Agent Harness (agent_tools + groq_chatbot)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import agent_tools as AT  # noqa: E402
import groq_chatbot as GC  # noqa: E402
import operational_engine as OE  # noqa: E402
import plan_checker as CHK  # noqa: E402


def _mock_ctx():
    res = {
        "params": {
            "event_name": "Harness Test Event",
            "event_type": "Cricket / Sports Match",
            "venue_name": "Uppal Stadium",
            "venue_latlon": (17.4065, 78.5505),
            "attendance": 39000,
            "start_time": "19:30",
            "event_date": "2026-12-15",
            "phase": "ingress",
            "shift_pct": 0.0,
        },
        "demand": {
            "total_vehicles": 13000,
            "total_pcu": 9000.0,
            "peak_bucket": "19:00",
            "peak_15min_pcu": 2500.0,
            "peak_hourly_pcu": 10000.0,
            "buses": 117,
            "metro_riders": 5850.0,
            "pedestrians": 3900.0,
            "persons": {"car": 19500, "2w": 9750, "metro": 5850, "walk": 3900},
            "vehicles": {"car": 6500, "2w": 6500},
        },
        "sum_opt": {"max_vc": 1.6, "congested": 12, "near": 10},
        "sum_naive": {"max_vc": 1.9, "congested": 16, "near": 8},
        "corridor": {"length_m": 1200, "free_min": 1.5, "unprotected_min": 5.2},
        "hotspots": pd.DataFrame([
            {"street": "Street 8", "road_type": "residential", "lanes": 1, "segments": 2, "load_pcu_hr": 2300, "capacity_pcu_hr": 1440, "vc": 1.6, "fed_by": "Uppal"},
            {"street": "Habsiguda Rd", "road_type": "primary", "lanes": 2, "segments": 3, "load_pcu_hr": 4000, "capacity_pcu_hr": 3420, "vc": 1.2, "fed_by": "Tarnaka"},
        ]),
        "table_opt": pd.DataFrame([
            {"name": "Street 8", "road_type": "residential", "lanes": 1, "load_pcu_hr": 2300, "capacity_pcu_hr": 1440, "vc": 1.6, "delay_sec": 45, "fed_by": "Uppal"},
        ]),
        "diversions": [
            {"tag": "[D-1]", "name": "Street 8", "vc": 1.6, "feasible": False, "extra_m": 0, "extra_s": 0, "note": "No detour"},
        ],
        "approaches": {"North": {"share": 0.3, "nodes": [1, 2], "latlon": (17.41, 78.55)}},
        "parking": [],
    }
    conf = CHK.run_checks(res, venue_key="uppal_stadium")
    ops = OE.compute_operational_decisions(None, res, venue_key="uppal_stadium")
    return {"res": res, "ops": ops, "conf": conf, "D": None, "venue_key": "uppal_stadium", "lang": "English"}


def test_18_tools_registered_and_read_tools_work():
    assert len(AT.TOOL_REGISTRY) == 18
    assert len(AT.AGENT_TOOL_SCHEMAS) == 18
    ctx = _mock_ctx()
    read_tools = [n for n in AT.TOOL_REGISTRY if n not in ("block_road_and_replan", "reset_road_blocks", "focus_map_view")]
    for name in read_tools:
        args = {"road_name": "Street 8"} if name == "get_road_details" else {}
        out = AT.dispatch_tool(name, args, ctx)
        parsed = json.loads(out)
        assert isinstance(parsed, dict)
        assert "error" not in parsed, f"Tool {name} returned error: {parsed}"


def test_focus_map_view_action_tool():
    ctx = _mock_ctx()
    out = json.loads(AT.dispatch_tool("focus_map_view", {"mode": "hospital"}, ctx))
    assert out["map_focus_mode"] == "hospital"
    assert ctx["map_focus_mode"] == "hospital"


def test_off_topic_guardrail_refuses_president_question():
    ctx = _mock_ctx()
    ans, src, used = GC.generate_harness_response("Who is the President of India?", ctx["res"], lang="English")
    assert src == "guardrail"
    assert used == []
    assert "cannot answer" in ans.lower()
    assert "only answer questions" in ans.lower()


def test_harness_multi_step_tool_loop():
    ctx = _mock_ctx()
    calls = {"n": 0}

    class _FakeCompletions:
        def create(self, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                tc = SimpleNamespace(
                    id="call_1",
                    function=SimpleNamespace(name="get_hotspots", arguments='{"top_n": 2}'),
                )
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[tc]))])
            if calls["n"] == 2:
                tc = SimpleNamespace(
                    id="call_2",
                    function=SimpleNamespace(name="focus_map_view", arguments='{"mode": "hospital"}'),
                )
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[tc]))])
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="Highlighted hospital route; Street 8 V/C is 1.6.", tool_calls=None))]
            )

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))
    ans, src, used = GC.generate_harness_response(
        "Show me the route to nearest hospital and worst hotspot",
        ctx["res"],
        ops=ctx["ops"],
        conf=ctx["conf"],
        client_override=fake_client,
        extra_ctx=ctx,
    )
    assert src == "harness"
    assert used == ["get_hotspots", "focus_map_view"]
    assert ctx["map_focus_mode"] == "hospital"
    assert "Street 8" in ans
