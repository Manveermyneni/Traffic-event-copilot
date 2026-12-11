"""
Groq Agentic Tool-Calling Harness for Traffic Event Co-Pilot.
- Runs a continuous multi-step tool-calling loop (up to 8 steps) across 23 domain tools
  (src/agent_tools.py) so the LLM retrieves exact figures from every dashboard source
  before finalizing its answer.
- Gracefully falls back to rule-based answers (src/police_chatbot.py) when offline
  or when GROQ_API_KEY is unavailable.
- Strictly single-language output: English OR Telugu (తెలుగు).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pandas as pd

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
except ImportError:
    pass

try:
    import police_chatbot as _PC
    _PC_AVAILABLE = True
except ImportError:
    _PC_AVAILABLE = False

import agent_tools as AT

_groq_client = None
_HARNESS_MODEL = "openai/gpt-oss-120b"
_FALLBACK_MODEL = "openai/gpt-oss-20b"
_MAX_HARNESS_STEPS = 8


def _get_groq_client():
    global _groq_client
    if _groq_client is not None:
        return _groq_client
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        from groq import Groq
        _groq_client = Groq(api_key=api_key)
        return _groq_client
    except ImportError:
        return None


def groq_available() -> bool:
    """Return True if the Groq client can be initialised."""
    return _get_groq_client() is not None


def _build_res_summary(res: dict[str, Any]) -> str:
    if not res:
        return "No scenario computed yet."
    P = res.get("params", {})
    dem = res.get("demand", {})
    so = res.get("sum_opt", {})
    return (
        f"EVENT: {P.get('event_name', 'Unknown')} | VENUE: {P.get('venue_name', '?')} | "
        f"PHASE: {P.get('phase', 'ingress')} | START: {P.get('start_time', '?')} | CROWD: {P.get('attendance', 0):,} | "
        f"VEHICLES: {dem.get('total_vehicles', 0):,} | MAX_VC: {so.get('max_vc', 0):.2f}"
    )


def _rule_or_fallback(query: str, res: dict[str, Any] | None, lang: str) -> tuple[str, str]:
    is_te = str(lang).strip() == "తెలుగు"
    if _PC_AVAILABLE:
        try:
            rule_ans = _PC.generate_police_response(query, res, lang=lang)
            if rule_ans and ("###" in rule_ans or len(rule_ans) > 80):
                return rule_ans, "rule"
        except Exception:
            pass
    if is_te:
        return (
            "క్షమించండి, ఈ ప్రశ్నకు నేను ఇప్పుడు సమాధానం ఇవ్వలేకపోతున్నాను. "
            "దయచేసి రద్దీ, మళ్లింపు, గ్రీన్ కారిడార్ లేదా పోలీసు మోహరింపు గురించి అడగండి.",
            "fallback",
        )
    return (
        "I can answer questions about hotspots, diversions, the emergency corridor, "
        "police deployment, predictions, signals, or parking.",
        "fallback",
    )


def is_clearly_off_topic(query: str) -> bool:
    """Detect obvious non-traffic general-knowledge queries so they are never answered."""
    q = str(query).strip().lower()
    off_topic_markers = (
        "president of", "prime minister", "pm of", "capital of", "who won", "weather in london",
        "recipe", "write a poem", "movie review", "cricket score", "stock price",
        "who is", "what is the capital", "tell me a joke", "solve this math",
    )
    domain_markers = (
        "traffic", "road", "route", "hospital", "corridor", "diversion", "hotspot",
        "signal", "barricade", "parking", "crowd", "pedestrian", "gate", "bus", "metro",
        "police", "officer", "plan", "event", "venue", "vc", "v/c", "pcu", "block",
        "closure", "predict", "forecast", "map", "highlight", "show", "reset", "cone",
        "ట్రాఫిక్", "రోడ్డు", "ఆసుపత్రి", "మళ్లింపు", "రద్దీ", "పోలీసు", "ప్లాన్", "సిగ్నల్",
    )
    if any(dm in q for dm in domain_markers):
        return False
    return any(om in q for om in off_topic_markers)


def _off_topic_refusal(lang: str) -> str:
    if str(lang).strip() == "తెలుగు":
        return (
            "క్షమించండి, నేను ఆ ప్రశ్నకు సమాధానం ఇవ్వలేను. "
            "నేను ఈ ట్రాఫిక్ ఈవెంట్ కో-పైలట్ ప్రణాళిక, రోడ్లు, మళ్లింపులు, సిగ్నల్స్ మరియు డాష్‌బోర్డ్‌కు సంబంధించిన ప్రశ్నలకు మాత్రమే సమాధానం ఇవ్వగలను."
        )
    return (
        "I cannot answer that. I can only answer questions and perform actions "
        "related to this Traffic Event Co-Pilot plan, routes, signals, predictions, and dashboard."
    )


def generate_harness_response(
    query: str,
    res: dict[str, Any] | None,
    lang: str = "English",
    chat_history: list[dict] | None = None,
    ops: dict[str, Any] | None = None,
    conf: dict[str, Any] | None = None,
    D: Any = None,
    venue_key: str = "uppal_stadium",
    client_override: Any = None,
    extra_ctx: dict[str, Any] | None = None,
) -> tuple[str, str, list[str]]:
    """
    Continuous multi-step tool-calling agent harness.
    Returns (answer_text, source, tools_used).
    """
    is_te = str(lang).strip() == "తెలుగు"
    if is_clearly_off_topic(query):
        return _off_topic_refusal(lang), "guardrail", []

    client = client_override or _get_groq_client()

    if client is None or not res:
        ans, src = _rule_or_fallback(query, res, lang)
        return ans, src, []

    ctx = extra_ctx if extra_ctx is not None else {}
    ctx.setdefault("res", res)
    ctx.setdefault("ops", ops)
    ctx.setdefault("conf", conf)
    ctx.setdefault("D", D)
    ctx.setdefault("venue_key", venue_key)
    ctx.setdefault("lang", lang)

    res_summary = _build_res_summary(res)
    lang_instruction = "Respond ONLY in Telugu (తెలుగు) script." if is_te else "Respond ONLY in English."

    system_prompt = f"""You are the Traffic Event Co-Pilot AI Agent Harness.
You have 18 domain tools to inspect the live simulation AND take actions (block a road and replan, reset blocks, or focus/highlight a specific route on the map).

STRICT RULES:
0. GREETINGS: If the user sends a greeting ("hi", "hello", "hey", "namaste", etc.), greet them warmly as their Traffic Event Co-Pilot for the active event and ask how you can help.
1. OFF-TOPIC REFUSAL: If the question is NOT about traffic event planning, roads, venues, hospitals, diversions, signals, barricades, crowd management, or dashboard actions (e.g. "Who is the PM of India?", "who is", trivia, general knowledge), DO NOT answer it and DO NOT call any tools. Reply ONLY with: "{_off_topic_refusal(lang)}"
2. USE REAL NAMES, NEVER CODES: Always refer to roads, junctions, hospitals, and landmarks by their real names (e.g. "Street 8", "Habsiguda Main Road", "Uppal X Roads", "Siris Hospital"). NEVER use internal tag codes like [H-1], [H-2], [D-1], [E-1], [P-1], or [B-1] in your responses.
3. ALWAYS call the relevant tool(s) first before answering — never guess numbers or hospital names.
4. PRACTICAL OPERATIONAL REASONING: When the user asks operational "what-if" or resource-shortage questions (e.g., "I don't have barricades available, how can I manage traffic?", or "Siris Hospital is closed, what is the next nearest hospital?"), call the relevant tools to inspect the affected roads/hospitals/signals/officers and give concrete, practical traffic-police alternatives grounded in those real road names and numbers.
5. If the user says a road is blocked / closed and asks to change the plan, call `block_road_and_replan(road_name=...)`.
6. If the user asks to show/highlight the route to a hospital (e.g. "Show route to Rajagiri Hospital" or "nearest hospital"), call `focus_map_view(mode="hospital", hospital_name=...)` and report ONLY the exact `streets_along_route`, `route_length_m`, and `free_min` returned by the tool — NEVER invent street names.
7. Label planning heuristics as ASSUMED. Keep answers concise, clear, and tactical.
8. {lang_instruction}

ACTIVE SCENARIO SNAPSHOT:
{res_summary}
"""

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    if chat_history:
        for msg in chat_history[-6:]:
            if msg.get("role") in ("user", "assistant") and msg.get("content"):
                messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": query})

    tools_used: list[str] = []
    model_name = _HARNESS_MODEL

    for _step in range(_MAX_HARNESS_STEPS):
        try:
            resp = client.chat.completions.create(
                model=model_name,
                messages=messages,
                tools=AT.AGENT_TOOL_SCHEMAS,
                tool_choice="auto",
                temperature=0.2,
                max_tokens=768,
            )
        except Exception:
            if model_name != _FALLBACK_MODEL:
                model_name = _FALLBACK_MODEL
                continue
            ans, src = _rule_or_fallback(query, res, lang)
            return ans, src, tools_used

        choice_msg = resp.choices[0].message
        tool_calls = getattr(choice_msg, "tool_calls", None)

        if tool_calls:
            messages.append({
                "role": "assistant",
                "content": choice_msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments or "{}",
                        },
                    }
                    for tc in tool_calls
                ],
            })
            for tc in tool_calls:
                t_name = tc.function.name
                try:
                    t_args = json.loads(tc.function.arguments or "{}")
                except Exception:
                    t_args = {}
                t_out = AT.dispatch_tool(t_name, t_args, ctx)
                tools_used.append(t_name)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": t_out,
                })
            continue

        final_text = (choice_msg.content or "").strip()
        if final_text:
            return final_text, ("harness" if tools_used else "groq"), tools_used
        break

    ans, src = _rule_or_fallback(query, res, lang)
    return ans, src, tools_used


def generate_response(
    query: str,
    res: dict[str, Any] | None,
    lang: str = "English",
    chat_history: list[dict] | None = None,
) -> tuple[str, str]:
    """
    Backwards-compatible 2-tuple entrypoint (rule-based first, Groq fallback).
    """
    ans, src = _rule_or_fallback(query, res, lang)
    if src == "rule":
        return ans, src
    h_ans, h_src, _ = generate_harness_response(query, res, lang=lang, chat_history=chat_history)
    return h_ans, h_src


def greeting(event_name: str, lang: str = "English") -> str:
    is_te = str(lang).strip() == "తెలుగు"
    if is_te:
        return (
            f"నమస్కారం, ఆఫీసర్. **{event_name}** ఈవెంట్ కోసం ట్రాఫిక్ ప్రణాళిక సిద్ధంగా ఉంది. "
            f"మీరు ఏదైనా ప్రశ్న అడగవచ్చు."
        )
    return (
        f"Hello, Officer. The traffic operation plan for **{event_name}** is ready. "
        f"How can I help you?"
    )


def source_badge(source: str, lang: str = "English", tools_used: list[str] | None = None) -> str:
    is_te = str(lang).strip() == "తెలుగు"
    if source == "guardrail":
        return "🛡️ Scope Guardrail" if not is_te else "🛡️ పరిధి నియంత్రణ"
    if source == "harness":
        trace = " → ".join(dict.fromkeys(tools_used or []))
        if is_te:
            return f"🤖 ఏజెంట్ హార్నెస్ ({trace})" if trace else "🤖 ఏజెంట్ హార్నెస్"
        return f"🤖 Agent Harness · Tools: `{trace}`" if trace else "🤖 Agent Harness"
    if source == "groq":
        return "🤖 AI-assisted (Groq)" if not is_te else "🤖 AI-సహాయం (Groq)"
    if source == "rule":
        return "📋 Plan data" if not is_te else "📋 ప్లాన్ డేటా"
    return "⚠️ Fallback" if not is_te else "⚠️ ఫాల్‌బ్యాక్"
