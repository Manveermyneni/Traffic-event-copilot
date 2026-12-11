"""
FastAPI Backend Wrapper for the React + Tailwind + Leaflet UI.
Calls existing src/ modules WITHOUT modifying any backend logic.
Run: C:\\Users\\HP\\AppData\\Local\\Programs\\Python\\Python314\\python.exe -m uvicorn api_server:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import sys
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

import event_engine as E  # noqa: E402
import executive_briefs as EB  # noqa: E402
import groq_chatbot as GC  # noqa: E402
import operational_engine as OE  # noqa: E402
import plan_checker as CHK  # noqa: E402
import prediction_engine as PE  # noqa: E402
import translations as TR  # noqa: E402
import venue_catalog as VC  # noqa: E402
import wizard as WIZ  # noqa: E402

app = FastAPI(title="Traffic Event Co-Pilot API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = ROOT / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

# Simple in-memory caches (avoid reloading OSM graphs repeatedly)
_NETWORK_CACHE: dict[str, tuple[Any, dict]] = {}
_PACK_CACHE: dict[str, Any] | None = None
_SESSIONS: dict[str, dict[str, Any]] = {}


def _get_pack():
    global _PACK_CACHE
    if _PACK_CACHE is None:
        _PACK_CACHE = E.load_pack()
    return _PACK_CACHE


def _get_network(net_path: Path):
    key = str(net_path)
    if key not in _NETWORK_CACHE:
        _NETWORK_CACHE[key] = E.build_network(net_path)
    return _NETWORK_CACHE[key]


def _edge_coords(D, u: int, v: int) -> list[list[float]]:
    try:
        g = D[u][v].get("geom")
        if g is not None and hasattr(g, "coords"):
            return [[float(lat), float(lon)] for lon, lat in g.coords]
    except Exception:
        pass
    lat1, lon1 = E.node_xy(D, u)
    lat2, lon2 = E.node_xy(D, v)
    return [[float(lat1), float(lon1)], [float(lat2), float(lon2)]]


def _build_map_payload(D, res: dict[str, Any], ops: dict[str, Any]) -> dict[str, Any]:
    venue_center = list(res.get("params", {}).get("venue_latlon") or E.STADIUM)
    roads = []
    tbl = res.get("table_opt", pd.DataFrame())
    if isinstance(tbl, pd.DataFrame) and not tbl.empty:
        for _, r in tbl.iterrows():
            if float(r.vc) < 0.5:
                continue
            roads.append({
                "coords": _edge_coords(D, int(r.u), int(r.v)),
                "name": str(r["name"]),
                "vc": round(float(r.vc), 2),
                "road_type": str(r.road_type),
                "lanes": int(r.lanes),
                "load": round(float(r.load_pcu_hr)),
                "cap": round(float(r.capacity_pcu_hr)),
            })

    hotspots = []
    for h in res.get("tagged_hotspots", [])[:6]:
        lat, lon = E.node_xy(D, int(h["v"]))
        hotspots.append({
            "tag": h["tag"],
            "street": h["street"],
            "vc": round(float(h["vc"]), 2),
            "lat": float(lat),
            "lon": float(lon),
            "fed_by": h.get("fed_by", ""),
        })

    diversions = []
    for d in res.get("diversions", []):
        if d.get("feasible") and d.get("path"):
            diversions.append({
                "tag": d.get("tag", "[D]"),
                "name": d.get("name", ""),
                "extra_m": d.get("extra_m", 0),
                "extra_s": d.get("extra_s", 0),
                "coords": [list(E.node_xy(D, n)) for n in d["path"]],
            })

    corridor = None
    if res.get("corridor"):
        c = res["corridor"]
        c_coords = []
        for u, v in c.get("edges", []):
            c_coords.append(_edge_coords(D, u, v))
        h_lat, h_lon = c.get("hospital_latlon") or (E.node_xy(D, c["path"][0]) if c.get("path") else venue_center)
        corridor = {
            "length_m": c.get("length_m", 0),
            "free_min": c.get("free_min", 0),
            "unprotected_min": c.get("unprotected_min", 0),
            "hospital_name": c.get("hospital_name", ""),
            "edges": c_coords,
            "hospital_latlon": [float(h_lat), float(h_lon)],
        }

    parking = [
        {"tag": p["tag"], "lat": float(p["xy"][0]), "lon": float(p["xy"][1])}
        for p in res.get("tagged_parking", [])[:3]
    ]
    signals = [s for s in ops.get("signals", []) if s.get("lat") is not None and s.get("lon") is not None]

    return {
        "venue_center": venue_center,
        "event_name": res.get("params", {}).get("event_name", "Event"),
        "roads": roads,
        "hotspots": hotspots,
        "diversions": diversions,
        "corridor": corridor,
        "parking": parking,
        "signals": signals,
    }


def _serialize_plan_response(session_id: str, sess: dict[str, Any], lang: str) -> dict[str, Any]:
    res = sess["res"]
    ops = sess["ops"]
    conf = sess["conf"]
    D = sess["D"]
    is_te = lang == "తెలుగు"

    base_rep = TR.build_telugu_report(res) if is_te else res["report"]
    full_rep = OE.build_12_section_report(base_rep, ops, res, conf, lang=lang)
    impact = EB.compute_before_after_impact(res)
    briefs = EB.build_agency_briefs(res, ops, lang=lang)
    dem, so, sn = res["demand"], res["sum_opt"], res["sum_naive"]

    hs_df = res.get("hotspots", pd.DataFrame())
    hotspots_list = hs_df.head(10).to_dict("records") if isinstance(hs_df, pd.DataFrame) and not hs_df.empty else []

    ev_dt = res["params"].get("event_date")
    show_post_review = ev_dt is not None and pd.to_datetime(ev_dt).date() < date.today()

    return {
        "session_id": session_id,
        "params": {**res["params"], "event_date": str(ev_dt or "")},
        "greeting": GC.greeting(res["params"].get("event_name", "Event"), lang),
        "impact": impact,
        "metrics": {
            "total_vehicles": dem["total_vehicles"],
            "peak_hourly_pcu": round(dem["peak_hourly_pcu"]),
            "max_vc": round(float(so["max_vc"]), 2),
            "vc_delta": round(float(so["max_vc"]) - float(sn["max_vc"]), 2),
            "congested": int(so["congested"]),
            "congested_delta": int(so["congested"]) - int(sn["congested"]),
        },
        "confidence": conf,
        "prediction": PE.predict_traffic(res, minutes_ahead=30, weather="clear"),
        "hotspots": hotspots_list,
        "signals": ops.get("signals", []),
        "closures": ops.get("closures", []),
        "barricades": ops.get("barricades", []),
        "total_officers": ops.get("total_officers", 0),
        "staged_timeline": [
            {"time": tm, "action_en": en, "action_te": te}
            for tm, en, te in ops.get("staged_timeline", [])
        ],
        "pedestrian": ops.get("pedestrian", {}),
        "egress_summary": sess.get("egress_summary"),
        "report_md": full_rep,
        "briefs": briefs,
        "map_data": _build_map_payload(D, res, ops),
        "map_focus_mode": sess.get("map_focus_mode", "all"),
        "blocked_roads": sess.get("blocked_roads", []),
        "show_post_review": show_post_review,
    }


class PlanRequest(BaseModel):
    venue_name: str = "Rajiv Gandhi International Cricket Stadium, Uppal"
    venue_latlon: list[float] | None = None
    event_name: str = "SRH IPL Match 2026"
    event_type: str = "Cricket / Sports Match"
    attendance: int = 39000
    event_date: str = ""
    start_time: str = "19:30"
    end_time: str = "22:30"
    phase: str = "ingress"
    private_pct: int = 60
    shift_pct: float = 0.0
    lang: str = "English"


class ChatRequest(BaseModel):
    session_id: str
    query: str
    lang: str = "English"
    chat_history: list[dict[str, Any]] = []


class ReviewRequest(BaseModel):
    session_id: str
    hotspots_accurate: bool = True
    diversions_feasible: bool = True
    corridor_clear: bool = True
    officers_deployed: int = 40
    missed_incidents: str = ""


@app.get("/")
def serve_index():
    idx = FRONTEND_DIR / "index.html"
    if not idx.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html not found")
    return FileResponse(str(idx))


@app.get("/api/catalog")
def api_catalog():
    sug = VC.get_hyderabad_location_suggestions()
    return {
        "venues": WIZ.WIZARD_VENUES,
        "all_locations": list(sug.keys()),
        "event_types": WIZ.WIZARD_EVENT_TYPES,
        "crowd_tiers": WIZ.WIZARD_CROWD_TIERS,
        "transport_presets": WIZ.WIZARD_TRANSPORT_PRESETS,
    }


@app.get("/api/geocode")
def api_geocode(q: str = Query(..., min_length=2)):
    hit = WIZ.geocode_hyderabad_place(q)
    if not hit:
        return {"found": False}
    return {"found": True, "lat": hit[0], "lon": hit[1], "display_name": hit[2]}


@app.get("/api/autocomplete")
def api_autocomplete(q: str = Query(..., min_length=2)):
    """Google Maps-style live location suggestions across Hyderabad & Telangana."""
    query = q.strip()
    ql = query.lower()
    results: list[dict[str, Any]] = []

    # 1. Instant local catalog matches
    sug = VC.get_hyderabad_location_suggestions()
    for name, info in sug.items():
        if ql in name.lower() or ql in str(info.get("area", "")).lower():
            results.append({
                "label": name,
                "short_name": name,
                "lat": float(info["lat"]),
                "lon": float(info["lon"]),
                "source": "catalog",
            })

    # 2. Live OpenStreetMap Nominatim bounded to Telangana (15.8..19.9, 77.2..81.3)
    try:
        search_q = query if "telangana" in ql or "hyderabad" in ql else f"{query}, Telangana, India"
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": search_q,
                "format": "json",
                "limit": 5,
                "viewbox": "77.2,19.9,81.3,15.8",
                "bounded": 1,
            },
            headers={"User-Agent": "TrafficEventCoPilot/1.0"},
            timeout=5,
        )
        if resp.ok:
            for item in resp.json():
                disp = str(item.get("display_name", query))
                short = ", ".join(p.strip() for p in disp.split(",")[:3])
                results.append({
                    "label": disp,
                    "short_name": short or query,
                    "lat": float(item["lat"]),
                    "lon": float(item["lon"]),
                    "source": "osm",
                })
    except Exception:
        pass

    return {"suggestions": results[:6]}


@app.post("/api/plan")
def api_create_plan(req: PlanRequest):
    sug = VC.get_hyderabad_location_suggestions()
    if req.venue_latlon and len(req.venue_latlon) == 2:
        latlon = (float(req.venue_latlon[0]), float(req.venue_latlon[1]))
        venue_key = f"custom_{abs(int(latlon[0]*100))}_{abs(int(latlon[1]*100))}"
    else:
        v_info = sug.get(req.venue_name, next(iter(sug.values())))
        latlon = (float(v_info["lat"]), float(v_info["lon"]))
        venue_key = v_info.get("key", "uppal_stadium")

    hosp = VC.nearest_hospital(latlon[0], latlon[1])
    hosp_latlon = (float(hosp["Latitude"]), float(hosp["Longitude"])) if hosp else None

    net_path = VC.get_road_network_path(venue_key, latlon[0], latlon[1])
    D, _ = _get_network(net_path)
    pack = _get_pack()

    try:
        ev_date = pd.to_datetime(req.event_date).date() if req.event_date else date.today()
    except Exception:
        ev_date = date.today()

    params = {
        "attendance": int(req.attendance),
        "start_time": req.start_time,
        "phase": req.phase,
        "mode_share": E.mode_share_with_private_total(req.private_pct / 100),
        "approach_share": dict(E.DEFAULT_APPROACH_SHARE),
        "shift_pct": float(req.shift_pct),
        "event_date": ev_date,
        "event_name": req.event_name,
        "venue_latlon": latlon,
        "hospital_latlon": hosp_latlon,
        "venue_name": req.venue_name,
        "event_type": req.event_type,
    }
    res = E.run_scenario(D, params, pack)
    # Also compute the After-Event (Exit) plan at end_time so both Arrival & Exit are delivered together
    res_egress = E.run_scenario(D, {**params, "phase": "egress", "start_time": req.end_time}, pack)
    eg_hs = res_egress.get("hotspots", pd.DataFrame())
    egress_summary = {
        "end_time": req.end_time,
        "total_vehicles": res_egress["demand"]["total_vehicles"],
        "peak_hourly_pcu": round(res_egress["demand"]["peak_hourly_pcu"]),
        "max_vc": round(float(res_egress["sum_opt"]["max_vc"]), 2),
        "congested": int(res_egress["sum_opt"]["congested"]),
        "top_roads": eg_hs["street"].head(4).tolist() if isinstance(eg_hs, pd.DataFrame) and not eg_hs.empty else [],
    }
    conf = CHK.run_checks(res, venue_key=venue_key)
    ops = OE.compute_operational_decisions(D, res, venue_key=venue_key)

    sid = uuid.uuid4().hex[:12]
    _SESSIONS[sid] = {
        "D": D,
        "base_D": D,
        "res": res,
        "egress_summary": egress_summary,
        "ops": ops,
        "conf": conf,
        "venue_key": venue_key,
        "blocked_roads": [],
        "map_focus_mode": "all",
    }
    return _serialize_plan_response(sid, _SESSIONS[sid], req.lang)


@app.post("/api/chat")
def api_chat(req: ChatRequest):
    sess = _SESSIONS.get(req.session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session expired; please regenerate the plan.")

    ctx = {
        "res": sess["res"],
        "ops": sess["ops"],
        "conf": sess["conf"],
        "D": sess["D"],
        "base_D": sess["base_D"],
        "pack": _get_pack(),
        "venue_key": sess["venue_key"],
        "lang": req.lang,
        "blocked_roads": list(sess.get("blocked_roads", [])),
        "map_focus_mode": sess.get("map_focus_mode", "all"),
        "plan_updated": False,
    }
    ans, src, tools_used = GC.generate_harness_response(
        req.query,
        sess["res"],
        lang=req.lang,
        chat_history=req.chat_history,
        ops=sess["ops"],
        conf=sess["conf"],
        D=sess["D"],
        venue_key=sess["venue_key"],
        extra_ctx=ctx,
    )
    if ctx.get("plan_updated"):
        sess["D"] = ctx["D"]
        sess["res"] = ctx["res"]
        sess["ops"] = ctx["ops"]
        sess["conf"] = ctx["conf"]
        sess["blocked_roads"] = ctx.get("blocked_roads", [])
    sess["map_focus_mode"] = ctx.get("map_focus_mode", "all")

    payload: dict[str, Any] = {
        "answer": ans,
        "source": src,
        "badge": GC.source_badge(src, req.lang, tools_used),
        "tools_used": tools_used,
        "map_focus_mode": sess["map_focus_mode"],
        "blocked_roads": sess["blocked_roads"],
        "plan_updated": bool(ctx.get("plan_updated")),
    }
    if ctx.get("plan_updated"):
        payload["updated_plan"] = _serialize_plan_response(req.session_id, sess, req.lang)
    return payload


@app.post("/api/reset-view")
def api_reset_view(session_id: str = Query(...), lang: str = Query("English")):
    sess = _SESSIONS.get(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    sess["map_focus_mode"] = "all"
    if sess.get("blocked_roads"):
        sess["D"] = sess["base_D"]
        sess["res"] = E.run_scenario(sess["base_D"], sess["res"]["params"], _get_pack())
        sess["conf"] = CHK.run_checks(sess["res"], venue_key=sess["venue_key"])
        sess["ops"] = OE.compute_operational_decisions(sess["base_D"], sess["res"], venue_key=sess["venue_key"])
        sess["blocked_roads"] = []
    return _serialize_plan_response(session_id, sess, lang)


@app.get("/api/predict")
def api_predict(session_id: str = Query(...), minutes_ahead: int = Query(30), weather: str = Query("clear")):
    sess = _SESSIONS.get(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    return PE.predict_traffic(sess["res"], minutes_ahead=minutes_ahead, weather=weather)


@app.get("/api/pdf")
def api_pdf(session_id: str = Query(...)):
    sess = _SESSIONS.get(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    pdf_bytes = EB.build_official_pdf(sess["res"], sess["ops"], sess["conf"])
    ev = str(sess["res"]["params"].get("event_name", "event")).replace(" ", "_")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="traffic_brief_{ev}.pdf"'},
    )


@app.post("/api/post-event-review")
def api_post_event_review(req: ReviewRequest):
    sess = _SESSIONS.get(req.session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    p = sess["res"]["params"]
    CHK.save_post_event_feedback({
        "venue_key": sess["venue_key"],
        "venue_name": p.get("venue_name", ""),
        "event_name": p.get("event_name", ""),
        "event_date": str(p.get("event_date", "")),
        "hotspots_accurate": req.hotspots_accurate,
        "diversions_feasible": req.diversions_feasible,
        "corridor_clear": req.corridor_clear,
        "officers_deployed": req.officers_deployed,
        "officers_recommended": max(10, int(round(int(p.get("attendance", 0)) / 500))),
        "missed_incidents": req.missed_incidents,
    })
    return {"saved": True}


if __name__ == "__main__":
    import threading
    import webbrowser
    import uvicorn

    threading.Timer(1.5, lambda: webbrowser.open("http://localhost:8000")).start()
    uvicorn.run(app, host="0.0.0.0", port=8000)
