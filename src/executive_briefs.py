"""
Executive Briefing & Multi-Agency Coordination Module (Top 3 Demo Features).
1. Before vs After Executive Impact summary (plain-language ROI metrics)
2. One-Click Official PDF Brief (A4 2-page printable order via matplotlib PdfPages)
3. Ready-to-Send Multi-Agency & Public Advisory Briefs (Public, Metro, Bus, Field Officers)
All heuristic estimates remain labelled ASSUMED.
"""
from __future__ import annotations

import io
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import pandas as pd


def compute_before_after_impact(res: dict[str, Any] | None) -> dict[str, Any]:
    """Translate raw V/C and corridor numbers into plain-language executive outcomes."""
    if not res:
        return {
            "roads_relieved": 0,
            "vc_reduction": 0.0,
            "ambulance_saved_min": 0.0,
            "free_min": 0.0,
            "unprotected_min": 0.0,
            "off_road_people": 0,
        }
    so = res.get("sum_opt", {})
    sn = res.get("sum_naive", {})
    dem = res.get("demand", {})
    corridor = res.get("corridor")

    roads_relieved = max(0, int(sn.get("congested", 0)) - int(so.get("congested", 0)))
    vc_reduction = max(0.0, round(float(sn.get("max_vc", 0.0)) - float(so.get("max_vc", 0.0)), 2))
    if corridor:
        free_m = float(corridor.get("free_min", 0.0))
        unprot_m = float(corridor.get("unprotected_min", 0.0))
        amb_saved = max(0.0, round(unprot_m - free_m, 1))
    else:
        free_m, unprot_m, amb_saved = 0.0, 0.0, 0.0

    off_road = int(round(float(dem.get("metro_riders", 0.0)) + float(dem.get("pedestrians", 0.0))))
    return {
        "roads_relieved": roads_relieved,
        "vc_reduction": vc_reduction,
        "ambulance_saved_min": amb_saved,
        "free_min": free_m,
        "unprotected_min": unprot_m,
        "off_road_people": off_road,
    }


def build_agency_briefs(
    res: dict[str, Any],
    ops: dict[str, Any],
    lang: str = "English",
) -> dict[str, dict[str, str]]:
    """Return 4 role-specific copy-ready briefs in the selected language only."""
    is_te = lang == "తెలుగు"
    P = res.get("params", {})
    dem = res.get("demand", {})
    hotspots = res.get("hotspots", pd.DataFrame())
    corridor = res.get("corridor")

    ev_name = P.get("event_name", "Event")
    venue = P.get("venue_name", "Event Venue")
    ev_date = str(P.get("event_date", ""))
    start_t = P.get("start_time", "19:30")
    top_roads = ", ".join(hotspots.head(3)["street"].tolist()) if isinstance(hotspots, pd.DataFrame) and not hotspots.empty else ("వేదిక పరిసర రోడ్లు" if is_te else "venue approach roads")
    metro_riders = int(round(float(dem.get("metro_riders", 0))))
    buses = int(dem.get("buses", 0))
    officers = int(ops.get("total_officers", 20))
    corr_txt = f"{corridor['length_m']:,} m ({corridor['free_min']} min)" if corridor else "N/A"

    if is_te:
        return {
            "public": {
                "title": "📢 ప్రజలు / X & వాట్సాప్ ట్రాఫిక్ సలహా",
                "text": (
                    f"ట్రాఫిక్ సలహా ({ev_name}): {ev_date}న {start_t} నుండి {venue} పరిసరాల్లో భారీ రద్దీ ఉండే అవకాశం ఉంది. "
                    f"దయచేసి {top_roads} మార్గాలను నివారించి ప్రత్యామ్నాయ మళ్లింపు [D] మార్గాలను లేదా మెట్రో / ప్రత్యేక బస్సులను ఉపయోగించండి."
                ),
            },
            "metro": {
                "title": "🚇 మెట్రో రైల్ (HMRL) సమన్వయ సందేశం",
                "text": (
                    f"HMRL అభ్యర్థన ({ev_name} - {ev_date}): సుమారు {metro_riders:,} మంది మెట్రో ప్రయాణికులు (ASSUMED) "
                    f"రాకపోకలు సాగించే అవకాశం ఉన్నందున {start_t} సమయంలో 5 నిమిషాలకు ఒక రైలు నడపాలని కోరడమైనది."
                ),
            },
            "rtc": {
                "title": "🚌 బస్సు సేవలు (TGSRTC) సమన్వయ సందేశం",
                "text": (
                    f"TGSRTC అభ్యర్థన ({ev_name} - {ev_date}): సుమారు {buses} ప్రత్యేక బస్సులు (ASSUMED) అవసరం. "
                    f"ప్రేక్షకుల నిష్క్రమణ కోసం గేట్ B [PED-2] వద్ద ప్రత్యేక బస్సు బేలను కేటాయించగలరు."
                ),
            },
            "officers": {
                "title": "👮 ఫీల్డ్ ఆఫీసర్ల వాట్సాప్ బందోబస్తు ఆర్డర్",
                "text": (
                    f"బందోబస్తు ఆర్డర్ ({ev_name} @ {venue}, {ev_date} {start_t}): మొత్తం ~{officers} సిబ్బంది (ASSUMED). "
                    f"T-60 నిమి: ప్రధాన [D] మళ్లింపులు & [SIGNAL] మార్పులు ప్రారంభించండి. "
                    f"T-30 నిమి: [B] బారికేడ్లు వేయండి. అత్యవసర గ్రీన్ కారిడార్ [E-1] ({corr_txt}) నిరంతరం క్లియర్‌గా ఉంచండి."
                ),
            },
        }

    return {
        "public": {
            "title": "📢 Public / X & WhatsApp Traffic Advisory",
            "text": (
                f"Traffic Advisory ({ev_name}): Heavy traffic expected around {venue} on {ev_date} from {start_t}. "
                f"Commuters are advised to avoid {top_roads} and use marked diversion [D] routes, Metro, or special event buses."
            ),
        },
        "metro": {
            "title": "🚇 Metro Rail (HMRL) Coordination Brief",
            "text": (
                f"HMRL Request ({ev_name} on {ev_date}): ~{metro_riders:,} Metro riders projected (ASSUMED). "
                f"Requesting 5-min peak train headway around {start_t} and crowd marshals at nearest station exits [PED-1]."
            ),
        },
        "rtc": {
            "title": "🚌 Special Bus (TGSRTC) Operations Brief",
            "text": (
                f"TGSRTC Request ({ev_name} on {ev_date}): Estimated {buses} special event buses required (ASSUMED). "
                f"Please stage dedicated shuttle bays at Gate B [PED-2] for staggered dispersal."
            ),
        },
        "officers": {
            "title": "👮 Field Officers WhatsApp Deployment Brief",
            "text": (
                f"Deployment Order ({ev_name} @ {venue}, {ev_date} {start_t}): Est. ~{officers} officers (ASSUMED). "
                f"T-60 min: Activate primary [D] diversions & [SIGNAL] green extensions. "
                f"T-30 min: Place [B] barricades. Keep Emergency Corridor [E-1] ({corr_txt}) strictly clear at all times."
            ),
        },
    }


def build_official_pdf(
    res: dict[str, Any],
    ops: dict[str, Any],
    conf: dict[str, Any],
) -> bytes:
    """
    Generate a crisp 2-page A4 printable Official Traffic Brief PDF in memory.
    Uses matplotlib PdfPages (zero extra dependencies).
    """
    P = res.get("params", {})
    dem = res.get("demand", {})
    so = res.get("sum_opt", {})
    corridor = res.get("corridor")
    hotspots = res.get("hotspots", pd.DataFrame())
    impact = compute_before_after_impact(res)

    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        # -------------------------------------------------------------- PAGE 1
        fig = plt.figure(figsize=(8.27, 11.69))
        ax = fig.add_axes([0, 0, 1, 1])
        ax.axis("off")

        # Navy Header Banner
        ax.add_patch(plt.Rectangle((0.04, 0.90), 0.92, 0.07, facecolor="#003580", edgecolor="none"))
        ax.text(0.06, 0.945, "TRAFFIC EVENT CO-PILOT — OFFICIAL OPERATION BRIEF", color="white", fontsize=13, fontweight="bold", va="center")
        ax.text(0.06, 0.918, f"Event: {P.get('event_name', 'Event')}  |  Venue: {P.get('venue_name', 'Venue')}  |  {P.get('event_date', '')} {P.get('start_time', '')} ({P.get('phase', 'ingress').upper()})", color="#dbeafe", fontsize=8.5, va="center")

        # Before vs After Executive Impact Strip
        ax.add_patch(plt.Rectangle((0.04, 0.81), 0.92, 0.072, facecolor="#eef4ff", edgecolor="#93c5fd", linewidth=1))
        ax.text(0.06, 0.862, "EXECUTIVE IMPACT SUMMARY (MODEL ESTIMATE)", color="#003580", fontsize=9, fontweight="bold")
        ax.text(0.06, 0.828, f"Roads Relieved: {impact['roads_relieved']} fewer over capacity   |   Max V/C Drop: -{impact['vc_reduction']:.2f}   |   Ambulance Saved: {impact['ambulance_saved_min']} min   |   Off-Road Transit: {impact['off_road_people']:,}", color="#0f172a", fontsize=8.8)

        # Key Tactical Numbers
        ax.text(0.04, 0.775, "1. KEY TACTICAL METRICS (PLANNING PARAMETERS ASSUMED)", color="#003580", fontsize=10, fontweight="bold")
        corr_str = f"{corridor['free_min']} min clear / {corridor['unprotected_min']} min congested" if corridor else "N/A"
        metrics_lines = [
            f"• Expected Crowd: {int(P.get('attendance', 0)):,}   |   Total Vehicles: {dem.get('total_vehicles', 0):,}   |   Peak Load: {dem.get('peak_hourly_pcu', 0):,.0f} PCU/h",
            f"• Optimised Max V/C: {so.get('max_vc', 0):.2f}   |   Roads Over Capacity: {so.get('congested', 0)}   |   Est. Officers Needed: ~{ops.get('total_officers', 0)} (ASSUMED)",
            f"• Protected Emergency Corridor [E-1]: {corr_str}",
        ]
        y = 0.745
        for ln in metrics_lines:
            ax.text(0.05, y, ln, fontsize=8.8, color="#1e293b")
            y -= 0.025

        # Hotspots [H]
        ax.text(0.04, 0.655, "2. CRITICAL BOTTLENECKS [H] & RECOMMENDED CLOSURES [CLOSE]", color="#003580", fontsize=10, fontweight="bold")
        y = 0.628
        if isinstance(hotspots, pd.DataFrame) and not hotspots.empty:
            for idx, (_, r) in enumerate(hotspots.head(6).iterrows()):
                ax.text(0.05, y, f"[H-{idx+1}] {str(r.get('street', ''))[:42]} — V/C {float(r.get('vc', 0)):.2f} (Load {float(r.get('load_pcu_hr', 0)):,.0f} / Cap {float(r.get('capacity_pcu_hr', 0)):,.0f} PCU/h)", fontsize=8.3, color="#1e293b")
                y -= 0.023
        y -= 0.015
        for cl in ops.get("closures", [])[:4]:
            ax.text(0.05, y, f"{cl['tag']} {cl['street'][:35]} ({cl['window']}) — {cl['reason_en']}", fontsize=8.3, color="#991b1b")
            y -= 0.023

        # Barricades [B]
        y -= 0.015
        ax.text(0.04, y, "3. BARRICADE & PERSONNEL DEPLOYMENT [B] (ASSUMED)", color="#003580", fontsize=10, fontweight="bold")
        y -= 0.026
        for b in ops.get("barricades", [])[:5]:
            ax.text(0.05, y, f"{b['tag']} {b['location'][:38]} — {b['type_en']} ({b['deploy_at']})", fontsize=8.3, color="#1e293b")
            y -= 0.023

        # Footer
        ax.text(0.04, 0.035, f"Page 1 of 2  |  Plan Reliability Score: {conf.get('overall_pct', 0)}% ({conf.get('passed', 0)}/{conf.get('total', 6)} checks · ASSUMED)", fontsize=8, color="#64748b")
        pdf.savefig(fig)
        plt.close(fig)

        # -------------------------------------------------------------- PAGE 2
        fig2 = plt.figure(figsize=(8.27, 11.69))
        ax2 = fig2.add_axes([0, 0, 1, 1])
        ax2.axis("off")

        ax2.text(0.04, 0.94, "4. STAGED DIVERSION ACTIVATION TIMELINE", color="#003580", fontsize=10, fontweight="bold")
        y = 0.91
        for tm, en_txt, _ in ops.get("staged_timeline", []):
            ax2.text(0.05, y, f"• {tm}: {en_txt}", fontsize=8.6, color="#1e293b")
            y -= 0.026

        y -= 0.02
        ax2.text(0.04, y, "5. TRAFFIC SIGNAL TIMING RECOMMENDATIONS [SIGNAL] (ASSUMED)", color="#003580", fontsize=10, fontweight="bold")
        y -= 0.026
        for sg in ops.get("signals", [])[:5]:
            ax2.text(0.05, y, f"{sg['tag']} {sg['name'][:30]} (V/C {sg['vc']}, {sg['cycle_s']}): {sg['action_en']} [{sg['activate']}]", fontsize=8.2, color="#1e293b")
            y -= 0.025

        y -= 0.02
        ped = ops.get("pedestrian", {})
        ax2.text(0.04, y, f"6. PEDESTRIAN & CROWD EXIT SEQUENCING [PED] (Est. {ped.get('total_pedestrians', 0):,} pedestrians)", color="#003580", fontsize=10, fontweight="bold")
        y -= 0.026
        for g in ped.get("gates", []):
            ax2.text(0.05, y, f"{g['tag']} {g['time']} — {g['gate']} -> {g['direction_en']} (~{g['crowd']:,} people, {g['marshals']} marshals)", fontsize=8.3, color="#1e293b")
            y -= 0.025

        y -= 0.025
        ax2.add_patch(plt.Rectangle((0.04, y - 0.065), 0.92, 0.075, facecolor="#fffbeb", edgecolor="#f59e0b", linewidth=1))
        ax2.text(0.06, y - 0.018, "DATA TRANSPARENCY NOTICE", color="#92400e", fontsize=9, fontweight="bold")
        ax2.text(0.06, y - 0.045, "Road geometry is from OpenStreetMap (REAL). Capacity, mode split, officer counts, and +15/30/60m forecasts are ASSUMED planning estimates.", color="#78350f", fontsize=8.1)

        ax2.text(0.04, 0.035, "Page 2 of 2  |  Traffic Event Co-Pilot", fontsize=8, color="#64748b")
        pdf.savefig(fig2)
        plt.close(fig2)

    buf.seek(0)
    return buf.getvalue()
