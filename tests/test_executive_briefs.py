"""Tests for Top 3 Executive Briefing features (src/executive_briefs.py)."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import executive_briefs as EB  # noqa: E402
import operational_engine as OE  # noqa: E402
import plan_checker as CHK  # noqa: E402


def _mock_res():
    return {
        "params": {
            "event_name": "Demo Event",
            "venue_name": "Uppal Stadium",
            "attendance": 39000,
            "start_time": "19:30",
            "event_date": "2026-12-10",
            "phase": "ingress",
        },
        "demand": {
            "total_vehicles": 13000,
            "peak_hourly_pcu": 10000.0,
            "peak_bucket": "19:00",
            "metro_riders": 5850.0,
            "pedestrians": 3900.0,
            "buses": 117,
            "persons": {"car": 19500, "2w": 9750, "metro": 5850, "walk": 3900},
        },
        "sum_opt": {"max_vc": 1.6, "congested": 12, "near": 10},
        "sum_naive": {"max_vc": 1.9, "congested": 16, "near": 8},
        "corridor": {"length_m": 1200, "free_min": 1.5, "unprotected_min": 5.2},
        "hotspots": pd.DataFrame([
            {"street": "Street 8", "road_type": "residential", "vc": 1.6, "load_pcu_hr": 2300, "capacity_pcu_hr": 1440},
            {"street": "Habsiguda Rd", "road_type": "primary", "vc": 1.2, "load_pcu_hr": 4000, "capacity_pcu_hr": 3420},
        ]),
        "diversions": [
            {"tag": "[D-1]", "name": "Street 8", "vc": 1.6, "feasible": False, "extra_m": 0},
        ],
    }


def test_before_after_impact():
    imp = EB.compute_before_after_impact(_mock_res())
    assert imp["roads_relieved"] == 4
    assert imp["vc_reduction"] == 0.30
    assert imp["ambulance_saved_min"] == 3.7
    assert imp["off_road_people"] == 9750


def test_agency_briefs_single_language():
    res = _mock_res()
    ops = OE.compute_operational_decisions(None, res, venue_key="uppal_stadium")
    en = EB.build_agency_briefs(res, ops, lang="English")
    te = EB.build_agency_briefs(res, ops, lang="తెలుగు")
    assert set(en.keys()) == {"public", "metro", "rtc", "officers"}
    assert "Demo Event" in en["public"]["text"]
    assert "ట్రాఫిక్ సలహా" in te["public"]["text"]


def test_official_pdf_generation():
    res = _mock_res()
    conf = CHK.run_checks(res, venue_key="uppal_stadium")
    ops = OE.compute_operational_decisions(None, res, venue_key="uppal_stadium")
    pdf_bytes = EB.build_official_pdf(res, ops, conf)
    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 5000
