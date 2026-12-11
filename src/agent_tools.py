"""
Domain-Specific Agent Tool Harness (18 Essential Tools: 15 Read + 3 Action)
for Traffic Event Co-Pilot.
- Read tools retrieve exact figures from `res`, `ops`, `conf`, and CSVs.
- Action tools can block a road & recompute the live plan, reset road blocks,
  or focus the map on a specific route (e.g., nearest hospital corridor).
"""
from __future__ import annotations

import copy
import json
from typing import Any, Callable

import pandas as pd

import event_engine as E
import executive_briefs as EB
import operational_engine as OE
import pedestrian_model as PM
import plan_checker as CHK
import prediction_engine as PE
import signal_layer as SL
import venue_catalog as VC


def _json(obj: Any) -> str:
    return json.dumps(obj, default=str, ensure_ascii=False)


# ---------------------------------------------------------------------------
# 15 Read / Analysis Tools
# ---------------------------------------------------------------------------
def t_get_event_overview(ctx: dict[str, Any], **_: Any) -> str:
    res = ctx.get("res") or {}
    p = res.get("params", {})
    return _json({
        "event_name": p.get("event_name"),
        "event_type": p.get("event_type"),
        "venue_name": p.get("venue_name"),
        "event_date": str(p.get("event_date", "")),
        "start_time": p.get("start_time"),
        "phase": p.get("phase"),
        "attendance": p.get("attendance"),
        "blocked_roads": ctx.get("blocked_roads", []),
    })


def t_get_demand_summary(ctx: dict[str, Any], **_: Any) -> str:
    res = ctx.get("res") or {}
    dem = res.get("demand", {})
    return _json({
        "total_vehicles": dem.get("total_vehicles"),
        "peak_bucket": dem.get("peak_bucket"),
        "peak_hourly_pcu": dem.get("peak_hourly_pcu"),
        "buses": dem.get("buses"),
        "metro_riders": dem.get("metro_riders"),
        "pedestrians": dem.get("pedestrians"),
        "note": "Mode split and PCU factors are ASSUMED.",
    })


def t_get_network_comparison(ctx: dict[str, Any], **_: Any) -> str:
    res = ctx.get("res") or {}
    return _json({
        "naive": res.get("sum_naive", {}),
        "optimised": res.get("sum_opt", {}),
        "executive_impact": EB.compute_before_after_impact(res),
    })


def t_get_hotspots(ctx: dict[str, Any], top_n: int = 8, **_: Any) -> str:
    res = ctx.get("res") or {}
    hs = res.get("hotspots", pd.DataFrame())
    if not isinstance(hs, pd.DataFrame) or hs.empty:
        return _json({"hotspots": []})
    cols = [c for c in ["street", "road_type", "lanes", "load_pcu_hr", "capacity_pcu_hr", "vc", "fed_by"] if c in hs.columns]
    rows = hs[cols].head(max(1, min(int(top_n), 15))).to_dict("records")
    for idx, r in enumerate(rows):
        r["tag"] = f"[H-{idx + 1}]"
    return _json({"hotspots": rows})


def t_get_road_details(ctx: dict[str, Any], road_name: str = "", **_: Any) -> str:
    res = ctx.get("res") or {}
    q = str(road_name).strip().lower()
    if not q:
        return _json({"error": "Provide a road_name."})
    tbl = res.get("table_opt", pd.DataFrame())
    if not isinstance(tbl, pd.DataFrame) or tbl.empty:
        return _json({"matches": []})
    sub = tbl[tbl["name"].astype(str).str.lower().str.contains(q, na=False)]
    cols = [c for c in ["name", "road_type", "lanes", "load_pcu_hr", "capacity_pcu_hr", "vc", "delay_sec", "fed_by"] if c in sub.columns]
    return _json({"query": road_name, "matches": sub[cols].head(6).to_dict("records")})


def t_get_diversions(ctx: dict[str, Any], only_feasible: bool = False, **_: Any) -> str:
    res = ctx.get("res") or {}
    divs = res.get("diversions", [])
    if only_feasible:
        divs = [d for d in divs if d.get("feasible")]
    return _json({
        "diversions": [
            {"tag": d.get("tag"), "name": d.get("name"), "vc": d.get("vc"), "feasible": d.get("feasible"), "extra_m": d.get("extra_m"), "extra_s": d.get("extra_s"), "note": d.get("note")}
            for d in divs
        ]
    })


def t_get_emergency_corridor(ctx: dict[str, Any], **_: Any) -> str:
    res = ctx.get("res") or {}
    c = res.get("corridor")
    if not c:
        return _json({"corridor": None, "note": "No hospital within 12 km radius."})
    return _json({
        "tag": "[E-1]",
        "length_m": c.get("length_m"),
        "free_min": c.get("free_min"),
        "unprotected_min": c.get("unprotected_min"),
        "hospital_is_placeholder": res.get("hospital_is_placeholder", True),
    })


_NON_EMERGENCY_KEYWORDS = (
    "fertility", "ivf", "dental", "eye ", "optical", "skin", "derma",
    "cosmetic", "hair", "ayurved", "homeo", "physiotherapy", "diagnostic",
)
_REAL_HOSPITAL_KEYWORDS = (
    "hospital", "clinic", "medical", "care", "health", "nursing",
    "trauma", "institute", "medicity", "apollo", "kims", "yashoda", "rainbow", "omega",
)


def _load_emergency_hospitals(v_lat: float, v_lon: float) -> list[dict[str, Any]]:
    """Load real multi-specialty / emergency hospitals sorted by distance, excluding fertility/dental/non-hospitals."""
    import math
    df = pd.read_csv(VC.HOSPITALS_CSV)
    rows = []
    for _, r in df.iterrows():
        h_name = str(r["Hospital_Name"]).strip()
        hl = h_name.lower()
        if any(kw in hl for kw in _NON_EMERGENCY_KEYWORDS):
            continue
        if not any(kw in hl for kw in _REAL_HOSPITAL_KEYWORDS):
            continue
        h_lat = float(r["Latitude"])
        h_lon = float(r["Longitude"])
        dlat = math.radians(h_lat - v_lat)
        dlon = math.radians(h_lon - v_lon)
        a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(v_lat)) * math.cos(math.radians(h_lat)) * math.sin(dlon / 2) ** 2
        dist_km = round(6371.0 * 2 * math.asin(math.sqrt(a)), 2)
        rows.append({
            "hospital_name": h_name,
            "area": str(r.get("Area", "")),
            "distance_km": dist_km,
            "latitude": h_lat,
            "longitude": h_lon,
        })
    rows.sort(key=lambda x: x["distance_km"])
    return rows


def t_get_nearest_hospitals(ctx: dict[str, Any], limit: int = 5, **_: Any) -> str:
    res = ctx.get("res") or {}
    latlon = res.get("params", {}).get("venue_latlon")
    if not latlon:
        return _json({"hospitals": []})
    v_lat, v_lon = float(latlon[0]), float(latlon[1])
    try:
        rows = _load_emergency_hospitals(v_lat, v_lon)
        return _json({"hospitals": rows[:max(1, min(int(limit), 10))]})
    except Exception:
        return _json({"nearest": VC.nearest_hospital(v_lat, v_lon)})


def t_get_parking_and_turnbacks(ctx: dict[str, Any], **_: Any) -> str:
    res = ctx.get("res") or {}
    turnbacks = []
    try:
        df = E.load_manual_locations()
        if not df.empty and "Type" in df.columns:
            tb = df[df["Type"].astype(str).str.strip().str.lower() == "turnback"]
            turnbacks = tb.head(10).to_dict("records")
    except Exception:
        pass
    return _json({
        "parking_zones": res.get("tagged_parking", [])[:3] or res.get("parking", [])[:3],
        "turnbacks": turnbacks,
    })


def t_get_police_advisories(ctx: dict[str, Any], **_: Any) -> str:
    res = ctx.get("res") or {}
    adv = res.get("advisory")
    if isinstance(adv, pd.DataFrame) and not adv.empty:
        cols = [c for c in ["Movement", "Vehicle_Class", "Diversion_Point", "Diverted_Route", "Window_Start", "Window_End"] if c in adv.columns]
        return _json({"advisories": adv[cols].drop_duplicates().head(12).to_dict("records")})
    return _json({"advisories": [], "note": "No advisory rows for this date."})


def t_get_traffic_prediction(ctx: dict[str, Any], minutes_ahead: int = 30, weather: str = "clear", **_: Any) -> str:
    return _json(PE.predict_traffic(ctx.get("res"), minutes_ahead=int(minutes_ahead), weather=str(weather)))


def t_get_traffic_signals(ctx: dict[str, Any], only_overrides: bool = False, **_: Any) -> str:
    ops = ctx.get("ops") or {}
    sigs = ops.get("signals") or SL.extract_signals(ctx.get("D"), ctx.get("res"), ctx.get("venue_key", "uppal_stadium"))
    if only_overrides:
        sigs = [s for s in sigs if float(s.get("vc", 0)) > 1.0 or "OVERRIDE" in str(s.get("action_en", "")).upper()]
    return _json({"signals": sigs})


def t_get_road_closures(ctx: dict[str, Any], **_: Any) -> str:
    ops = ctx.get("ops") or {}
    return _json({"closures": ops.get("closures", [])})


def t_get_barricades_and_personnel(ctx: dict[str, Any], **_: Any) -> str:
    ops = ctx.get("ops") or {}
    return _json({
        "total_officers_assumed": ops.get("total_officers", 0),
        "barricades": ops.get("barricades", []),
        "staged_timeline": [{"time": t, "action": en} for t, en, _ in ops.get("staged_timeline", [])],
    })


def t_get_pedestrian_and_confidence(ctx: dict[str, Any], **_: Any) -> str:
    ops = ctx.get("ops") or {}
    ped = ops.get("pedestrian") or PM.build_pedestrian_plan(ctx.get("res"))
    conf = ctx.get("conf") or CHK.run_checks(ctx.get("res"), venue_key=ctx.get("venue_key"))
    return _json({"pedestrian": ped, "confidence": conf})


# ---------------------------------------------------------------------------
# 3 Action Tools (Live Plan Modification & Map Control)
# ---------------------------------------------------------------------------
def t_block_road_and_replan(ctx: dict[str, Any], road_name: str = "", **_: Any) -> str:
    """Block a road by name in the working road graph and recompute the live traffic plan."""
    q = str(road_name).strip().lower()
    D = ctx.get("D")
    res = ctx.get("res")
    if not q:
        return _json({"error": "Specify road_name to block."})
    if D is None or res is None:
        return _json({"error": "Road graph not loaded in current session."})

    D_mod = copy.deepcopy(D)
    removed = 0
    matched_names: set[str] = set()
    to_remove = []
    for u, v, d in D_mod.edges(data=True):
        nm = d.get("name", "")
        if isinstance(nm, list):
            nm = " ".join(str(x) for x in nm)
        if q in str(nm).lower():
            to_remove.append((u, v))
            matched_names.add(str(nm))

    for u, v in to_remove:
        D_mod.remove_edge(u, v)
        removed += 1

    if removed == 0:
        return _json({"status": "not_found", "message": f"No road matching '{road_name}' found in network."})

    pack = ctx.get("pack") or E.load_pack()
    new_res = E.run_scenario(D_mod, res["params"], pack)
    venue_key = ctx.get("venue_key", "uppal_stadium")
    new_conf = CHK.run_checks(new_res, venue_key=venue_key)
    new_ops = OE.compute_operational_decisions(D_mod, new_res, venue_key=venue_key)

    ctx["D"] = D_mod
    ctx["res"] = new_res
    ctx["conf"] = new_conf
    ctx["ops"] = new_ops
    ctx["plan_updated"] = True
    blocked = list(ctx.get("blocked_roads", []))
    blocked.append(road_name)
    ctx["blocked_roads"] = blocked

    return _json({
        "status": "recomputed",
        "blocked_segments": removed,
        "matched_roads": sorted(matched_names)[:5],
        "new_max_vc": new_res["sum_opt"]["max_vc"],
        "new_roads_over_cap": new_res["sum_opt"]["congested"],
        "new_top_hotspots": new_res["hotspots"]["street"].head(3).tolist() if not new_res["hotspots"].empty else [],
    })


def t_reset_road_blocks(ctx: dict[str, Any], **_: Any) -> str:
    """Clear all agent-applied road blocks and restore the original network plan."""
    base_D = ctx.get("base_D")
    res = ctx.get("res")
    if base_D is None or res is None:
        return _json({"status": "noop", "message": "No active road blocks to reset."})
    pack = ctx.get("pack") or E.load_pack()
    new_res = E.run_scenario(base_D, res["params"], pack)
    venue_key = ctx.get("venue_key", "uppal_stadium")
    ctx["D"] = base_D
    ctx["res"] = new_res
    ctx["conf"] = CHK.run_checks(new_res, venue_key=venue_key)
    ctx["ops"] = OE.compute_operational_decisions(base_D, new_res, venue_key=venue_key)
    ctx["blocked_roads"] = []
    ctx["plan_updated"] = True
    return _json({"status": "reset", "new_max_vc": new_res["sum_opt"]["max_vc"]})


def t_focus_map_view(ctx: dict[str, Any], mode: str = "hospital", hospital_name: str = "", **_: Any) -> str:
    """
    Highlight ONLY a specific route/layer on the map: hospital, diversions, hotspots, signals, or all.
    If mode == 'hospital' and hospital_name is provided, computes the actual shortest road path
    on D to that hospital and updates the highlighted corridor on the live map.
    """
    valid = {"all", "hospital", "diversions", "hotspots", "signals"}
    m = str(mode).strip().lower()
    if m not in valid:
        m = "all"
    ctx["map_focus_mode"] = m

    if m == "hospital" and hospital_name and ctx.get("D") is not None and ctx.get("res") is not None:
        import networkx as nx
        D = ctx["D"]
        res = ctx["res"]
        latlon = res.get("params", {}).get("venue_latlon")
        if latlon:
            hospitals = _load_emergency_hospitals(float(latlon[0]), float(latlon[1]))
            q = hospital_name.strip().lower()
            match = next((h for h in hospitals if q in h["hospital_name"].lower()), None)
            if match is None:
                import difflib
                names = [h["hospital_name"] for h in hospitals]
                close = difflib.get_close_matches(hospital_name.strip(), names, n=1, cutoff=0.4)
                if close:
                    match = next((h for h in hospitals if h["hospital_name"] == close[0]), None)
            if match:
                v_node = E.nearest_node(D, float(latlon[0]), float(latlon[1]))
                h_node = E.nearest_node(D, match["latitude"], match["longitude"])
                try:
                    try:
                        path = nx.shortest_path(D, v_node, h_node, weight="t_opt")
                    except nx.NetworkXNoPath:
                        path = nx.shortest_path(D, h_node, v_node, weight="t_opt")
                    edges = list(zip(path[:-1], path[1:]))
                    length_m = round(sum(float(D[u][v].get("length", 0)) for u, v in edges))
                    free_min = round(sum(float(D[u][v].get("t0", 0)) for u, v in edges) / 60.0, 1)
                    unprot_min = round(sum(float(D[u][v].get("t_opt", D[u][v].get("t0", 0))) for u, v in edges) / 60.0, 1)
                    streets = []
                    for u, v in edges:
                        nm = D[u][v].get("name", "")
                        if isinstance(nm, list):
                            nm = nm[0]
                        nm = str(nm or "").strip()
                        if nm and (not streets or streets[-1] != nm):
                            streets.append(nm)
                    res["corridor"] = {
                        "path": path,
                        "edges": edges,
                        "length_m": length_m,
                        "free_min": free_min,
                        "unprotected_min": max(free_min, unprot_min),
                        "hospital_name": match["hospital_name"],
                        "hospital_latlon": [match["latitude"], match["longitude"]],
                    }
                    ctx["plan_updated"] = True
                    return _json({
                        "map_focus_mode": "hospital",
                        "hospital_name": match["hospital_name"],
                        "distance_km": match["distance_km"],
                        "route_length_m": length_m,
                        "free_min": free_min,
                        "unprotected_min": max(free_min, unprot_min),
                        "streets_along_route": streets,
                    })
                except Exception as exc:
                    return _json({"map_focus_mode": "hospital", "error": f"Could not route to {match['hospital_name']}: {exc}"})

    return _json({"map_focus_mode": m, "message": f"Map updated to highlight '{m}'."})


# ---------------------------------------------------------------------------
# Tool Registry & Schemas (18 Tools)
# ---------------------------------------------------------------------------
TOOL_REGISTRY: dict[str, Callable[..., str]] = {
    "get_event_overview": t_get_event_overview,
    "get_demand_summary": t_get_demand_summary,
    "get_network_comparison": t_get_network_comparison,
    "get_hotspots": t_get_hotspots,
    "get_road_details": t_get_road_details,
    "get_diversions": t_get_diversions,
    "get_emergency_corridor": t_get_emergency_corridor,
    "get_nearest_hospitals": t_get_nearest_hospitals,
    "get_parking_and_turnbacks": t_get_parking_and_turnbacks,
    "get_police_advisories": t_get_police_advisories,
    "get_traffic_prediction": t_get_traffic_prediction,
    "get_traffic_signals": t_get_traffic_signals,
    "get_road_closures": t_get_road_closures,
    "get_barricades_and_personnel": t_get_barricades_and_personnel,
    "get_pedestrian_and_confidence": t_get_pedestrian_and_confidence,
    "block_road_and_replan": t_block_road_and_replan,
    "reset_road_blocks": t_reset_road_blocks,
    "focus_map_view": t_focus_map_view,
}


def _schema(name: str, desc: str, props: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {"type": "object", "properties": props or {}},
        },
    }


AGENT_TOOL_SCHEMAS: list[dict[str, Any]] = [
    _schema("get_event_overview", "Read event name, venue, date, start time, phase, crowd, and any blocked roads."),
    _schema("get_demand_summary", "Read total vehicles, peak PCU/h, peak 15-min bucket, buses, Metro riders, and pedestrians."),
    _schema("get_network_comparison", "Compare naive vs optimised routing and Before/After executive impact."),
    _schema("get_hotspots", "List top congested bottleneck roads [H] with V/C, load, capacity, and streams.", {"top_n": {"type": "integer"}}),
    _schema("get_road_details", "Look up load, capacity, V/C, and delay for a specific road by name.", {"road_name": {"type": "string"}}),
    _schema("get_diversions", "Read diversion routes [D] with feasibility and detour penalties.", {"only_feasible": {"type": "boolean"}}),
    _schema("get_emergency_corridor", "Read emergency hospital corridor [E-1] distance and clear vs congested ETA."),
    _schema("get_nearest_hospitals", "Read top nearest verified hospitals sorted by distance (km) from the venue.", {"limit": {"type": "integer", "description": "Number of nearest hospitals to return (default 5)."}}),
    _schema("get_parking_and_turnbacks", "Read primary parking clusters [P] and police turn-back checkpoints."),
    _schema("get_police_advisories", "Read official police advisory diversions for the event date."),
    _schema("get_traffic_prediction", "Forecast road V/C +15, +30, or +60 min ahead under clear/rain/fog weather.", {"minutes_ahead": {"type": "integer", "enum": [15, 30, 60]}, "weather": {"type": "string", "enum": ["clear", "rain", "fog"]}}),
    _schema("get_traffic_signals", "Read traffic signals [SIGNAL] and recommended cycle overrides.", {"only_overrides": {"type": "boolean"}}),
    _schema("get_road_closures", "Read recommended road closures [CLOSE] with time windows."),
    _schema("get_barricades_and_personnel", "Read barricade placements [B], officer counts (ASSUMED), and staged timeline."),
    _schema("get_pedestrian_and_confidence", "Read crowd exit gates [PED-1..4], crush risk, and 6-check reliability score."),
    _schema("block_road_and_replan", "ACTION: Block a named road due to an incident/roadblock and immediately recompute the traffic plan.", {"road_name": {"type": "string", "description": "Name of the road to block, e.g. 'Habsiguda' or 'Street 8'."}}),
    _schema("reset_road_blocks", "ACTION: Clear all temporary road blocks and restore the baseline plan."),
    _schema("focus_map_view", "ACTION: Highlight ONLY a specific route/layer on the live map. When mode='hospital' and hospital_name is given, computes and draws the actual shortest road path to that hospital.", {"mode": {"type": "string", "enum": ["hospital", "diversions", "hotspots", "signals", "all"]}, "hospital_name": {"type": "string", "description": "Optional specific hospital name (e.g. 'Rajagiri Hospitals') to route to on the map."}}),
]


def dispatch_tool(name: str, args: dict[str, Any] | None, ctx: dict[str, Any]) -> str:
    fn = TOOL_REGISTRY.get(name)
    if fn is None:
        return _json({"error": f"Unknown tool: {name}"})
    try:
        return fn(ctx, **(args or {}))
    except Exception as exc:
        return _json({"error": f"Tool {name} failed: {exc}"})
