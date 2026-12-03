"""
Gemini-style Conversational Guided Onboarding for Traffic Event Co-Pilot.
- Strictly single-language (English ONLY when English selected; Telugu ONLY when తెలుగు selected).
- Pure click-through suggestion chips inside the chat dialogue + optional typing escape hatches.
- Supports map-accurate location typing (OSM Nominatim geocoding for Hyderabad),
  exact vs ASSUMED crowd tracking, transport/vehicle share step, and per-row Edit on Overview.
"""
from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
import requests
import streamlit as st

import venue_catalog as VC

WIZARD_VENUES: list[dict[str, Any]] = [
    {"catalog_key": "Rajiv Gandhi International Cricket Stadium, Uppal", "icon": "🏟️", "en": "Uppal Stadium", "te": "ఉప్పల్ స్టేడియం", "sub_en": "Rachakonda · ~39,000", "sub_te": "రాచకొండ · ~39,000"},
    {"catalog_key": "Gachibowli Stadium", "icon": "🏟️", "en": "Gachibowli Stadium", "te": "గచ్చిబౌలి స్టేడియం", "sub_en": "Cyberabad · ~30,000", "sub_te": "సైబరాబాద్ · ~30,000"},
    {"catalog_key": "Lal Bahadur Shastri Stadium (LB Stadium), Basheerbagh", "icon": "🏟️", "en": "LB Stadium", "te": "ఎల్బీ స్టేడియం", "sub_en": "Hyd City · ~25,000", "sub_te": "హైదరాబాద్ సిటీ · ~25,000"},
    {"catalog_key": "Shilpakala Vedika, Madhapur", "icon": "🎭", "en": "Shilpakala Vedika", "te": "శిల్పకళా వేదిక", "sub_en": "Cyberabad · ~5,000", "sub_te": "సైబరాబాద్ · ~5,000"},
    {"catalog_key": "HITEX Exhibition Centre, Madhapur", "icon": "🏛️", "en": "HITEX Centre", "te": "హైటెక్స్ సెంటర్", "sub_en": "Cyberabad · ~20,000", "sub_te": "సైబరాబాద్ · ~20,000"},
    {"catalog_key": "Parade Ground, Secunderabad", "icon": "🎖️", "en": "Parade Ground", "te": "పరేడ్ గ్రౌండ్", "sub_en": "Hyd City · ~60,000", "sub_te": "హైదరాబాద్ సిటీ · ~60,000"},
]

WIZARD_EVENT_TYPES: list[dict[str, str]] = [
    {"icon": "🏏", "en": "Cricket / Sports Match", "te": "క్రికెట్ / క్రీడా మ్యాచ్", "name_en": "IPL / Cricket Match", "name_te": "ఐపీఎల్ / క్రికెట్ మ్యాచ్"},
    {"icon": "🎵", "en": "Concert / Music Show", "te": "సంగీత కచేరీ / షో", "name_en": "Live Music Concert", "name_te": "సంగీత కచేరీ"},
    {"icon": "🕌", "en": "Religious / Procession", "te": "మతపరమైన వేడుక / ఊరేగింపు", "name_en": "Religious Gathering", "name_te": "మతపరమైన వేడుక"},
    {"icon": "🏛️", "en": "Political Rally / Gathering", "te": "రాజకీయ సభ / ర్యాలీ", "name_en": "Public Rally", "name_te": "రాజకీయ సభ"},
    {"icon": "🏃", "en": "Marathon / Festival", "te": "మారథాన్ / ఉత్సవం", "name_en": "City Marathon / Festival", "name_te": "మారథాన్ / ఉత్సవం"},
    {"icon": "🎪", "en": "Exhibition / Trade Fair", "te": "ప్రదర్శన / జాతర", "name_en": "Exhibition / Trade Fair", "name_te": "ప్రదర్శన / జాతర"},
    {"icon": "⚽", "en": "Football / Athletics", "te": "ఫుట్‌బాల్ / అథ్లెటిక్స్", "name_en": "Football Match", "name_te": "ఫుట్‌బాల్ మ్యాచ్"},
    {"icon": "🎓", "en": "VIP Movement / Conference", "te": "వీఐపీ పర్యటన / సదస్సు", "name_en": "VIP Conference", "name_te": "వీఐపీ సదస్సు"},
]

WIZARD_CROWD_TIERS: list[dict[str, Any]] = [
    {"icon": "🟢", "en": "Small · Under 10,000", "te": "చిన్నది · 10,000 కన్నా తక్కువ", "val": 7500},
    {"icon": "🟡", "en": "Medium · 10,000 – 30,000", "te": "మధ్యస్థం · 10,000 – 30,000", "val": 20000},
    {"icon": "🟠", "en": "Large · 30,000 – 60,000", "te": "పెద్దది · 30,000 – 60,000", "val": 39000},
    {"icon": "🔴", "en": "Massive · 60,000+ (ASSUMED)", "te": "అతిపెద్దది · 60,000+ (ASSUMED)", "val": 75000},
]

WIZARD_TRANSPORT_PRESETS: list[dict[str, Any]] = [
    {"icon": "🚗", "en": "High Private Vehicles (75%)", "te": "ఎక్కువ స్వంత వాహనాలు (75%)", "private_pct": 75, "shift_pct": 0},
    {"icon": "⚖️", "en": "Balanced Mix (60% · Default)", "te": "సమతుల్య మిశ్రమం (60%)", "private_pct": 60, "shift_pct": 0},
    {"icon": "🚇", "en": "Metro / Bus Heavy (40% + 15% shift)", "te": "మెట్రో / బస్సు ప్రాధాన్యం (40%)", "private_pct": 40, "shift_pct": 15},
]


def geocode_hyderabad_place(query: str) -> tuple[float, float, str] | None:
    """
    Resolve a typed Hyderabad landmark/address to exact (lat, lon, display_name)
    using OpenStreetMap Nominatim bounded to Greater Hyderabad.
    """
    q = query.strip()
    if not q:
        return None
    search_q = q if "hyderabad" in q.lower() else f"{q}, Hyderabad, Telangana, India"
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": search_q,
                "format": "json",
                "limit": 1,
                "viewbox": "78.20,17.65,78.75,17.15",
                "bounded": 1,
            },
            headers={"User-Agent": "TrafficEventCoPilot/1.0"},
            timeout=6,
        )
        if resp.ok:
            hits = resp.json()
            if hits:
                return float(hits[0]["lat"]), float(hits[0]["lon"]), str(hits[0].get("display_name", q))
    except Exception:
        pass
    return None


def _init_wizard_state() -> None:
    if "wizard_step" not in st.session_state:
        st.session_state["wizard_step"] = 0
    if "wizard_data" not in st.session_state:
        st.session_state["wizard_data"] = {
            "venue_name": "Rajiv Gandhi International Cricket Stadium, Uppal",
            "venue_label_en": "Uppal Stadium",
            "venue_label_te": "ఉప్పల్ స్టేడియం",
            "venue_latlon": None,
            "event_type": "Cricket / Sports Match",
            "event_type_te": "క్రికెట్ / క్రీడా మ్యాచ్",
            "event_name": "SRH IPL Match 2026",
            "attendance": 39000,
            "crowd_is_exact": False,
            "event_date": date.today(),
            "start_time": "19:30",
            "phase": "ingress",
            "private_pct": 60,
            "shift_pct": 0,
        }


def _lbl(en: str, te: str, is_te: bool) -> str:
    return te if is_te else en


def render_wizard(events_df: pd.DataFrame | None = None, lang: str = "English") -> dict[str, Any] | None:
    """
    Render the Gemini-style conversational onboarding wizard (Steps 0..5).
    Strictly displays ONLY the selected language (`English` or `తెలుగు`).
    Returns the confirmed parameters dict when officer clicks Proceed, else None.
    """
    _init_wizard_state()
    is_te = lang == "తెలుగు"
    step = int(st.session_state["wizard_step"])
    data = st.session_state["wizard_data"]

    badge = _lbl("TRAFFIC EVENT CO-PILOT · AI COMMAND", "ట్రాఫిక్ ఈవెంట్ కో-పైలట్ · ఏఐ కమాండ్", is_te)
    hero_q = _lbl("Where should we start?", "మనం ఎక్కడి నుండి ప్రారంభిద్దాం?", is_te)
    hero_sub = _lbl(
        "Tap a suggestion below to configure your event plan — or type exact details where needed.",
        "ఈవెంట్ ప్రణాళిక కోసం దిగువ సూచనలను క్లిక్ చేయండి — అవసరమైతే ఖచ్చితమైన వివరాలను టైప్ చేయండి.",
        is_te,
    )
    st.markdown(
        f"""
        <div class="gemini-hero">
            <div class="gemini-hero-badge"><span class="live-dot"></span> {badge}</div>
            <h1>{hero_q}</h1>
            <p>{hero_sub}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 6-Stage Visual Progress Stepper
    step_labels = (
        ["① వేదిక", "② ఈవెంట్", "③ జనసమూహం", "④ సమయం", "⑤ వాహనాలు", "⑥ సమీక్ష"]
        if is_te
        else ["① Venue", "② Event", "③ Crowd", "④ Schedule", "⑤ Transport", "⑥ Overview"]
    )
    pills_html = []
    for i, slbl in enumerate(step_labels):
        cls = "step-pill done" if i < step else ("step-pill active" if i == step else "step-pill")
        pills_html.append(f"<span class='{cls}'>{slbl}</span>")
    st.markdown(f"<div class='stepper-row'>{''.join(pills_html)}</div>", unsafe_allow_html=True)

    _, center_col, _ = st.columns([0.1, 0.8, 0.1])
    with center_col:
        # Conversational trail of completed steps (each with an inline Edit button)
        def _trail_row(user_text: str, target_step: int) -> None:
            tc1, tc2 = st.columns([0.86, 0.14])
            with tc1:
                with st.chat_message("user"):
                    st.markdown(user_text)
            with tc2:
                if st.button(_lbl("✏️ Edit", "✏️ మార్చు", is_te), key=f"trail_edit_{target_step}_{step}", use_container_width=True):
                    st.session_state["wizard_step"] = target_step
                    st.rerun()

        if step >= 1:
            with st.chat_message("assistant"):
                st.markdown(_lbl("Which venue or area in Hyderabad is the event at?", "హైదరాబాద్‌లో ఈవెంట్ ఏ వేదిక లేదా ప్రాంతంలో జరుగుతుంది?", is_te))
            v_disp = data.get("venue_label_te" if is_te else "venue_label_en", data["venue_name"])
            coord_note = f" `({data['venue_latlon'][0]:.4f}, {data['venue_latlon'][1]:.4f})`" if data.get("venue_latlon") else ""
            _trail_row(f"📍 **{v_disp}**{coord_note}", 0)

        if step >= 2:
            with st.chat_message("assistant"):
                st.markdown(_lbl("What type of event are we planning for?", "మనం ఏ రకమైన ఈవెంట్ కోసం ప్లాన్ చేస్తున్నాము?", is_te))
            et_disp = data.get("event_type_te", data["event_type"]) if is_te else data["event_type"]
            _trail_row(f"🎪 **{data['event_name']}** ({et_disp})", 1)

        if step >= 3:
            with st.chat_message("assistant"):
                st.markdown(_lbl("What is the expected crowd size?", "అంచనా ప్రేక్షకుల సంఖ్య ఎంత?", is_te))
            c_tag = _lbl("Exact", "ఖచ్చితమైనది", is_te) if data.get("crowd_is_exact") else "ASSUMED"
            _trail_row(f"👥 **{data['attendance']:,}** *({c_tag})*", 2)

        if step >= 4:
            with st.chat_message("assistant"):
                st.markdown(_lbl("When does the event start, and which phase should we plan?", "ఈవెంట్ ఎప్పుడు ప్రారంభమవుతుంది మరియు ఏ దశను ప్లాన్ చేయాలి?", is_te))
            ph_txt = _lbl("Ingress (arriving)" if data["phase"] == "ingress" else "Egress (leaving)", "రాక (Ingress)" if data["phase"] == "ingress" else "నిష్క్రమణ (Egress)", is_te)
            _trail_row(f"📅 **{data['event_date']} · {data['start_time']} · {ph_txt}**", 3)

        if step >= 5:
            with st.chat_message("assistant"):
                st.markdown(_lbl("What is the expected private vehicle vs public transit share?", "ప్రయాణికుల వాహన విభజన (స్వంత వాహనాలు vs మెట్రో/బస్సు) ఎలా ఉంటుంది?", is_te))
            _trail_row(
                _lbl(
                    f"🚗 **{data.get('private_pct', 60)}% private/hired** · Metro shift **{data.get('shift_pct', 0)}%**",
                    f"🚗 **{data.get('private_pct', 60)}% స్వంత/అద్దె వాహనాలు** · మెట్రో మళ్లింపు **{data.get('shift_pct', 0)}%**",
                    is_te,
                ),
                4,
            )

        # ------------------------------------------------------------------ STEP 0: VENUE (TAP OR TYPE + MAP GEOCODE)
        if step == 0:
            with st.chat_message("assistant"):
                st.markdown(_lbl(
                    "**Step 1 of 5:** Select a Hyderabad venue or type any exact map location:",
                    "**దశ 1 / 5:** హైదరాబాద్ వేదికను ఎంచుకోండి లేదా ఖచ్చితమైన ప్రాంతాన్ని టైప్ చేయండి:",
                    is_te,
                ))
            suggestions = VC.get_hyderabad_location_suggestions()
            cols = st.columns(3)
            for idx, v in enumerate(WIZARD_VENUES):
                with cols[idx % 3]:
                    name = v["te"] if is_te else v["en"]
                    sub = v["sub_te"] if is_te else v["sub_en"]
                    if st.button(f"{v['icon']} {name}\n\n`{sub}`", key=f"wiz_v_{idx}", use_container_width=True):
                        data["venue_name"] = v["catalog_key"]
                        data["venue_label_en"] = v["en"]
                        data["venue_label_te"] = v["te"]
                        data["venue_latlon"] = None
                        cat_info = suggestions.get(v["catalog_key"], {})
                        if cat_info.get("capacity"):
                            data["attendance"] = int(cat_info["capacity"])
                            data["crowd_is_exact"] = False
                        st.session_state["wizard_step"] = 1
                        st.rerun()

            with st.expander(_lbl("🔍 Type exact location / search Hyderabad map", "🔍 ఖచ్చితమైన ప్రాంతాన్ని టైప్ చేయండి (మ్యాప్ శోధన)", is_te)):
                typed_loc = st.text_input(
                    _lbl("Type any landmark, road, or area in Hyderabad", "హైదరాబాద్‌లో ఏదైనా ప్రాంతం లేదా మైలురాయి పేరు టైప్ చేయండి", is_te),
                    placeholder="e.g. Charminar, Mindspace Madhapur, Necklace Road...",
                    key="wiz_typed_loc",
                )
                c_find, c_pick = st.columns(2)
                if c_find.button(_lbl("📍 Find on Map & Use →", "📍 మ్యాప్‌లో గుర్తించి కొనసాగండి →", is_te), key="wiz_geocode_go", type="primary", use_container_width=True):
                    if typed_loc.strip():
                        geo = geocode_hyderabad_place(typed_loc)
                        if geo:
                            lat, lon, disp = geo
                            data["venue_name"] = typed_loc.strip()
                            data["venue_label_en"] = typed_loc.strip()
                            data["venue_label_te"] = typed_loc.strip()
                            data["venue_latlon"] = (lat, lon)
                            st.session_state["wizard_step"] = 1
                            st.rerun()
                        else:
                            st.warning(_lbl("Could not geocode online. Pick from the catalog list below or enter coordinates.", "మ్యాప్‌లో కనుగొనలేకపోయాము. దిగువ జాబితా నుండి ఎంచుకోండి.", is_te))

                all_locs = list(suggestions.keys())
                picked = st.selectbox(_lbl("Or choose from full Hyderabad catalog", "లేదా పూర్తి హైదరాబాద్ జాబితా నుండి ఎంచుకోండి", is_te), all_locs, key="wiz_other_loc")
                if c_pick.button(_lbl("Use Catalog Location →", "జాబితా వేదికను ఎంచుకోండి →", is_te), key="wiz_other_loc_go", use_container_width=True):
                    data["venue_name"] = picked
                    data["venue_label_en"] = picked
                    data["venue_label_te"] = picked
                    data["venue_latlon"] = None
                    st.session_state["wizard_step"] = 1
                    st.rerun()
            return None

        # ------------------------------------------------------------------ STEP 1: EVENT TYPE
        if step == 1:
            with st.chat_message("assistant"):
                st.markdown(_lbl("**Step 2 of 5:** What kind of event is this?", "**దశ 2 / 5:** ఇది ఏ రకమైన ఈవెంట్?", is_te))
            cols = st.columns(4)
            for idx, et in enumerate(WIZARD_EVENT_TYPES):
                with cols[idx % 4]:
                    lbl = et["te"] if is_te else et["en"]
                    if st.button(f"{et['icon']} {lbl}", key=f"wiz_et_{idx}", use_container_width=True):
                        data["event_type"] = et["en"]
                        data["event_type_te"] = et["te"]
                        data["event_name"] = et["name_te"] if is_te else et["name_en"]
                        st.session_state["wizard_step"] = 2
                        st.rerun()

            with st.expander(_lbl("✏️ Other / Custom event name", "✏️ ఇతర ఈవెంట్ పేరు టైప్ చేయండి", is_te)):
                custom_ev = st.text_input(_lbl("Event Name", "ఈవెంట్ పేరు", is_te), value=data.get("event_name", ""), key="wiz_custom_ev")
                if st.button(_lbl("Continue →", "కొనసాగండి →", is_te), key="wiz_custom_ev_go", type="primary"):
                    if custom_ev.strip():
                        data["event_name"] = custom_ev.strip()
                    st.session_state["wizard_step"] = 2
                    st.rerun()
            return None

        # ------------------------------------------------------------------ STEP 2: CROWD SIZE (TIER OR EXACT)
        if step == 2:
            with st.chat_message("assistant"):
                st.markdown(_lbl(
                    "**Step 3 of 5:** Tap an estimated crowd tier or enter the exact crowd count:",
                    "**దశ 3 / 5:** అంచనా జనసమూహాన్ని ఎంచుకోండి లేదా ఖచ్చితమైన సంఖ్యను నమోదు చేయండి:",
                    is_te,
                ))
            cols = st.columns(2)
            for idx, tier in enumerate(WIZARD_CROWD_TIERS):
                with cols[idx % 2]:
                    lbl = tier["te"] if is_te else tier["en"]
                    if st.button(f"{tier['icon']} {lbl}", key=f"wiz_cr_{idx}", use_container_width=True):
                        data["attendance"] = int(tier["val"])
                        data["crowd_is_exact"] = False
                        st.session_state["wizard_step"] = 3
                        st.rerun()

            with st.expander(_lbl("✏️ Enter exact crowd number", "✏️ ఖచ్చితమైన సంఖ్యను నమోదు చేయండి", is_te)):
                exact_n = st.number_input(_lbl("Exact Expected Attendance", "ఖచ్చితమైన హాజరు సంఖ్య", is_te), 1000, 150000, int(data.get("attendance", 39000)), 25, key="wiz_exact_crowd")
                if st.button(_lbl("Use Exact Count →", "ఖచ్చితమైన సంఖ్యను ఉపయోగించండి →", is_te), key="wiz_exact_crowd_go", type="primary"):
                    data["attendance"] = int(exact_n)
                    data["crowd_is_exact"] = True
                    st.session_state["wizard_step"] = 3
                    st.rerun()
            return None

        # ------------------------------------------------------------------ STEP 3: SCHEDULE
        if step == 3:
            with st.chat_message("assistant"):
                st.markdown(_lbl("**Step 4 of 5:** Pick a quick schedule slot or advisory date:", "**దశ 4 / 5:** సమయం మరియు తేదీని ఎంచుకోండి:", is_te))

            quick_slots = [
                ("🌙 19:30 · Ingress", "🌙 19:30 · రాక (Ingress)", "19:30", "ingress"),
                ("☀️ 15:30 · Ingress", "☀️ 15:30 · రాక (Ingress)", "15:30", "ingress"),
                ("🚦 22:30 · Egress", "🚦 22:30 · నిష్క్రమణ (Egress)", "22:30", "egress"),
                ("🌅 06:30 · Morning", "🌅 06:30 · ఉదయం (Ingress)", "06:30", "ingress"),
            ]
            qcols = st.columns(4)
            for idx, (en_q, te_q, tm_q, ph_q) in enumerate(quick_slots):
                with qcols[idx]:
                    if st.button(te_q if is_te else en_q, key=f"wiz_slot_{idx}", use_container_width=True):
                        if data.get("event_date", date.today()) < date.today():
                            data["event_date"] = date.today()
                        data["start_time"] = tm_q
                        data["phase"] = ph_q
                        st.session_state["wizard_step"] = 4
                        st.rerun()

            # Only show upcoming (today or future) advisory dates; never past dates
            today_dt = date.today()
            ev_rows: list[dict[str, Any]] = []
            if isinstance(events_df, list):
                for r in events_df:
                    if not isinstance(r, dict):
                        continue
                    try:
                        r_dt = pd.to_datetime(r.get("date")).date()
                    except Exception:
                        continue
                    if r_dt >= today_dt:
                        ev_rows.append({"Date": r_dt, "Start_Time": r.get("start", "19:30"), "Event_Name": r.get("name", "Scheduled Event")})
                    if len(ev_rows) >= 3:
                        break
            elif isinstance(events_df, pd.DataFrame) and not events_df.empty and "Date" in events_df.columns:
                for _, r in events_df.iterrows():
                    try:
                        r_dt = pd.to_datetime(r.get("Date")).date()
                    except Exception:
                        continue
                    if r_dt >= today_dt:
                        ev_rows.append(r.to_dict())
                    if len(ev_rows) >= 3:
                        break

            if ev_rows:
                st.caption(_lbl("Or tap an upcoming Police Advisory date:", "లేదా పోలీసు అడ్వైజరీ తేదీని ఎంచుకోండి:", is_te))
                scols = st.columns(len(ev_rows))
                for idx, r in enumerate(ev_rows):
                    dt_str = str(r.get("Date", "2026-04-15"))[:10]
                    tm_str = str(r.get("Start_Time", "19:30"))[:5]
                    lbl_ev = str(r.get("Event_Name", "Scheduled Event"))
                    with scols[idx]:
                        if st.button(f"📅 {dt_str} · {tm_str}\n\n{lbl_ev[:22]}", key=f"wiz_dt_{idx}", use_container_width=True):
                            try:
                                data["event_date"] = pd.to_datetime(dt_str).date()
                            except Exception:
                                pass
                            data["start_time"] = tm_str
                            data["event_name"] = lbl_ev
                            st.session_state["wizard_step"] = 4
                            st.rerun()

            with st.expander(_lbl("📅 Custom date / time", "📅 వేరే తేదీ / సమయం", is_te)):
                c1, c2, c3 = st.columns(3)
                today_min = date.today()
                cur_dt = data.get("event_date", today_min)
                if cur_dt < today_min:
                    cur_dt = today_min
                picked_dt = c1.date_input(_lbl("Date", "తేదీ", is_te), value=cur_dt, min_value=today_min, key="wiz_date_in")
                picked_tm = c2.text_input(_lbl("Time (HH:MM)", "సమయం (HH:MM)", is_te), value=data.get("start_time", "19:30"), key="wiz_time_in")
                picked_ph = c3.radio(_lbl("Phase", "దశ", is_te), ["ingress", "egress"], format_func=lambda x: _lbl("Ingress" if x == "ingress" else "Egress", "రాక (Ingress)" if x == "ingress" else "నిష్క్రమణ (Egress)", is_te), key="wiz_phase_in")
                if st.button(_lbl("Continue →", "కొనసాగండి →", is_te), type="primary", key="wiz_dt_next"):
                    data["event_date"] = picked_dt
                    data["start_time"] = picked_tm.strip() or "19:30"
                    data["phase"] = picked_ph
                    st.session_state["wizard_step"] = 4
                    st.rerun()
            return None

        # ------------------------------------------------------------------ STEP 4: TRANSPORT / VEHICLE TOGGLE
        if step == 4:
            with st.chat_message("assistant"):
                st.markdown(_lbl(
                    "**Step 5 of 5:** Select expected vehicle mix *(private vehicles vs Metro/bus)*:",
                    "**దశ 5 / 5:** వాహనాల మిశ్రమాన్ని ఎంచుకోండి *(స్వంత వాహనాలు vs మెట్రో/బస్సు)*:",
                    is_te,
                ))
            pcols = st.columns(3)
            for idx, tp in enumerate(WIZARD_TRANSPORT_PRESETS):
                with pcols[idx]:
                    if st.button(f"{tp['icon']} {tp['te'] if is_te else tp['en']}", key=f"wiz_tr_{idx}", use_container_width=True):
                        data["private_pct"] = tp["private_pct"]
                        data["shift_pct"] = tp["shift_pct"]
                        st.session_state["wizard_step"] = 5
                        st.rerun()

            custom_veh_toggle = st.toggle(
                _lbl("🎛️ Customise vehicle share & Metro shift", "🎛️ స్వంత వాహనం & మెట్రో శాతాన్ని అనుకూలీకరించండి", is_te),
                value=False,
                key="wiz_veh_toggle",
            )
            if custom_veh_toggle:
                s1, s2 = st.columns(2)
                pv = s1.slider(_lbl("Private/hired vehicle share (%)", "స్వంత/అద్దె వాహనాల శాతం (%)", is_te), 20, 90, int(data.get("private_pct", 60)), key="wiz_pv_sl")
                ms = s2.slider(_lbl("What-if metro shift (%)", "మెట్రోకు మళ్లింపు (%)", is_te), 0, 40, int(data.get("shift_pct", 0)), key="wiz_ms_sl")
                if st.button(_lbl("Continue to Overview →", "సమీక్షకు వెళ్లండి →", is_te), type="primary", key="wiz_tr_go"):
                    data["private_pct"] = int(pv)
                    data["shift_pct"] = int(ms)
                    st.session_state["wizard_step"] = 5
                    st.rerun()
            return None

        # ------------------------------------------------------------------ STEP 5: OVERVIEW WITH PER-ROW EDIT BUTTONS
        with st.chat_message("assistant"):
            st.markdown("### " + _lbl("📋 Selected Event Overview", "📋 ఎంచుకున్న వివరాల సమీక్ష (Overview)", is_te))

            v_disp = data.get("venue_label_te" if is_te else "venue_label_en", data["venue_name"])
            et_disp = data.get("event_type_te", data["event_type"]) if is_te else data["event_type"]
            ph_disp = _lbl("Ingress (arriving)" if data["phase"] == "ingress" else "Egress (leaving)", "రాక (Ingress)" if data["phase"] == "ingress" else "నిష్క్రమణ (Egress)", is_te)
            crowd_lbl = (
                f"{data['attendance']:,} ({_lbl('Exact', 'ఖచ్చితమైన సంఖ్య', is_te)})"
                if data.get("crowd_is_exact")
                else f"~{data['attendance']:,} (ASSUMED)"
            )

            rows = [
                (0, f"📍 **{_lbl('Venue', 'వేదిక', is_te)}:** {v_disp}"),
                (1, f"🎪 **{_lbl('Event', 'ఈవెంట్', is_te)}:** {data['event_name']} ({et_disp})"),
                (2, f"👥 **{_lbl('Expected Crowd', 'అంచనా హాజరు', is_te)}:** {crowd_lbl}"),
                (3, f"📅 **{_lbl('Schedule', 'సమయం', is_te)}:** {data['event_date']} at {data['start_time']} · {ph_disp}"),
                (4, f"🚗 **{_lbl('Vehicle Mix', 'వాహన మిశ్రమం', is_te)}:** {data.get('private_pct', 60)}% private · {data.get('shift_pct', 0)}% metro shift"),
            ]
            for target_step, row_txt in rows:
                rc1, rc2 = st.columns([0.82, 0.18])
                rc1.markdown(row_txt)
                if rc2.button(_lbl("✏️ Edit", "✏️ మార్చు", is_te), key=f"wiz_row_edit_{target_step}", use_container_width=True):
                    st.session_state["wizard_step"] = target_step
                    st.rerun()

        if st.button(_lbl("▶ Proceed & Create Traffic Plan", "▶ కొనసాగండి & ట్రాఫిక్ ప్రణాళిక రూపొందించండి", is_te), type="primary", use_container_width=True, key="wiz_proceed"):
            return dict(data)
    return None
