const { useState, useEffect, useRef } = React;
const html = htm.bind(React.createElement);

const todayISO = () => new Date().toISOString().slice(0, 10);

function TrafficMap({ mapData, focusMode, showSignals }) {
  const mapRef = useRef(null);
  const leafletRef = useRef(null);
  const layerGroupRef = useRef(null);

  useEffect(() => {
    if (!mapRef.current || leafletRef.current) return;
    const center = mapData?.venue_center || [17.4065, 78.5505];
    const map = L.map(mapRef.current).setView(center, 14);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);
    leafletRef.current = map;
    layerGroupRef.current = L.layerGroup().addTo(map);
    return () => {
      map.remove();
      leafletRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = leafletRef.current;
    const lg = layerGroupRef.current;
    if (!map || !lg || !mapData) return;

    lg.clearLayers();
    const showAll = focusMode === 'all';

    if (showAll || focusMode === 'hotspots') {
      (mapData.roads || []).forEach((r) => {
        // Show all active event corridors (>= 0.45 V/C) so main highway approaches connect visually to the venue
        if (showAll && r.vc < 0.45) return;
        const color = r.vc > 1.0 ? '#dc2626' : r.vc >= 0.8 ? '#f59e0b' : '#16a34a';
        L.polyline(r.coords, { color, weight: r.vc >= 0.8 ? 4.5 : 3, opacity: r.vc >= 0.8 ? 0.92 : 0.65 })
          .bindTooltip(`<b>${r.name}</b><br/>${r.vc > 1.0 ? 'Heavy Jam' : r.vc >= 0.8 ? 'Busy' : 'Smooth Approach'} (V/C ${r.vc})`)
          .addTo(lg);
      });
      (mapData.hotspots || []).forEach((h) => {
        L.circleMarker([h.lat, h.lon], {
          radius: 8,
          color: '#991b1b',
          fillColor: h.vc > 1.0 ? '#ef4444' : '#f97316',
          fillOpacity: 0.95,
          weight: 2,
        })
          .bindTooltip(`<b>${h.street}</b><br/>Congestion V/C: <b>${h.vc}</b><br/>From: ${h.fed_by || 'Main approach'}`)
          .addTo(lg);
      });
    }

    if ((showAll || focusMode === 'hospital') && mapData.corridor) {
      const c = mapData.corridor;
      const hName = c.hospital_name || 'Nearest Emergency Hospital';
      (c.edges || []).forEach((coords) => {
        L.polyline(coords, {
          color: '#7e22ce',
          weight: focusMode === 'hospital' ? 7 : 5,
          opacity: 0.95,
          dashArray: showAll ? '8, 6' : null,
        })
          .bindTooltip(`<b>Route to ${hName}</b><br/>Clear ETA: ${c.free_min} min | In traffic: ${c.unprotected_min} min`)
          .addTo(lg);
      });
      if (c.hospital_latlon) {
        L.circleMarker(c.hospital_latlon, {
          radius: 10, color: '#581c87', fillColor: '#a855f7', fillOpacity: 1, weight: 2,
        })
          .bindTooltip(`<b>🏥 ${hName}</b><br/>ETA: ${c.free_min} min`)
          .addTo(lg);
      }
    }

    if (showAll || focusMode === 'diversions') {
      (mapData.diversions || []).forEach((d) => {
        L.polyline(d.coords, { color: '#2563eb', weight: focusMode === 'diversions' ? 6 : 4, dashArray: '5, 6', opacity: 0.9 })
          .bindTooltip(`<b>Diversion via ${d.name}</b><br/>+${d.extra_m}m (+${d.extra_s}s)`)
          .addTo(lg);
      });
    }

    if (showAll) {
      (mapData.parking || []).forEach((p, idx) => {
        L.circleMarker([p.lat, p.lon], { radius: 7, color: '#0f766e', fillColor: '#14b8a6', fillOpacity: 0.9, weight: 2 })
          .bindTooltip(`<b>Parking Zone ${idx + 1}</b>`)
          .addTo(lg);
      });
    }

    if ((showAll || focusMode === 'signals') && showSignals) {
      (mapData.signals || []).forEach((s) => {
        L.circleMarker([s.lat, s.lon], { radius: 6, color: '#0369a1', fillColor: '#38bdf8', fillOpacity: 0.95, weight: 2 })
          .bindTooltip(`<b>${s.name}</b><br/>V/C: ${s.vc} | ${s.cycle_s}<br/>${s.action_en}`)
          .addTo(lg);
      });
    }

    if (mapData.venue_center) {
      L.circleMarker(mapData.venue_center, { radius: 10, color: '#1e3a8a', fillColor: '#2563eb', fillOpacity: 1, weight: 3 })
        .bindTooltip(`<b>Venue: ${mapData.event_name}</b>`)
        .addTo(lg);
      map.setView(mapData.venue_center, 14);
    }
    setTimeout(() => map.invalidateSize(), 120);
  }, [mapData, focusMode, showSignals]);

  return html`<div ref=${mapRef} class="w-full h-[calc(100vh-250px)] min-h-[520px] rounded-2xl border border-slate-200 dark:border-slate-700 shadow-sm z-0"></div>`;
}

function App() {
  const [lang, setLang] = useState('English');
  const isTe = lang === 'తెలుగు';
  const lbl = (en, te) => (isTe ? te : en);

  const [catalog, setCatalog] = useState(null);
  const [started, setStarted] = useState(false);
  const [welcomeInput, setWelcomeInput] = useState('');
  const [onboardMsgs, setOnboardMsgs] = useState([]);
  const [step, setStep] = useState(0);
  const [wiz, setWiz] = useState({
    venue_name: 'Rajiv Gandhi International Cricket Stadium, Uppal',
    venue_label_en: 'Uppal Stadium',
    venue_label_te: 'ఉప్పల్ స్టేడియం',
    venue_latlon: null,
    event_type: 'Cricket / Sports Match',
    event_type_te: 'క్రికెట్ / క్రీడా మ్యాచ్',
    event_name: 'SRH IPL Match 2026',
    attendance: 39000,
    crowd_is_exact: false,
    event_date: todayISO(),
    start_time: '19:30',
    end_time: '22:30',
    phase: 'ingress',
    private_pct: 60,
    shift_pct: 0,
  });

  const [typedLoc, setTypedLoc] = useState('');
  const [geoErr, setGeoErr] = useState('');
  const [locSuggestions, setLocSuggestions] = useState([]);
  const [showCustomLoc, setShowCustomLoc] = useState(false);
  const [customEv, setCustomEv] = useState('');
  const [exactCrowd, setExactCrowd] = useState(39000);
  const [showCustomVeh, setShowCustomVeh] = useState(false);

  const [plan, setPlan] = useState(null);
  const [loadingPlan, setLoadingPlan] = useState(false);
  const [chatHistory, setChatHistory] = useState([]);
  const [chatInput, setChatInput] = useState('');
  const [sendingChat, setSendingChat] = useState(false);
  const [activeTab, setActiveTab] = useState('map');
  const [showSignals, setShowSignals] = useState(true);
  const [predHorizon, setPredHorizon] = useState(30);
  const [predWeather, setPredWeather] = useState('clear');
  const [predData, setPredData] = useState(null);
  const [copiedKey, setCopiedKey] = useState('');
  const [reviewSent, setReviewSent] = useState(false);
  const [showRawReport, setShowRawReport] = useState(false);

  const vcBadge = (vc) => {
    const v = Number(vc || 0);
    if (v > 1.5) return { cls: 'bg-red-500/15 text-red-700 dark:text-red-300 border-red-500/30', txt: lbl('🔴 Severe Jam Risk', '🔴 తీవ్ర రద్దీ ప్రమాదం') };
    if (v > 1.0) return { cls: 'bg-orange-500/15 text-orange-700 dark:text-orange-300 border-orange-500/30', txt: lbl('🟠 Heavy Traffic', '🟠 భారీ ట్రాఫిక్') };
    if (v >= 0.8) return { cls: 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30', txt: lbl('🟡 Busy', '🟡 రద్దీగా ఉంటుంది') };
    return { cls: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30', txt: lbl('🟢 Smooth Flow', '🟢 సాధారణ ప్రవాహం') };
  };

  useEffect(() => {
    fetch('/api/catalog').then((r) => r.json()).then(setCatalog).catch(() => {});
  }, []);

  // Debounced Google Maps-style autocomplete when typing a place on Step 0
  useEffect(() => {
    if (!started || step !== 0 || plan) { setLocSuggestions([]); return; }
    const q = (welcomeInput || typedLoc).trim();
    if (q.length < 2) { setLocSuggestions([]); return; }
    const timer = setTimeout(async () => {
      try {
        const r = await fetch(`/api/autocomplete?q=${encodeURIComponent(q)}`);
        const d = await r.json();
        setLocSuggestions(d.suggestions || []);
      } catch {
        setLocSuggestions([]);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [welcomeInput, typedLoc, started, step, plan]);

  const generatePlan = async () => {
    setLoadingPlan(true);
    try {
      const resp = await fetch('/api/plan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          venue_name: wiz.venue_name,
          venue_latlon: wiz.venue_latlon,
          event_name: wiz.event_name,
          event_type: wiz.event_type,
          attendance: Number(wiz.attendance),
          event_date: wiz.event_date,
          start_time: wiz.start_time,
          end_time: wiz.end_time,
          phase: 'ingress',
          private_pct: Number(wiz.private_pct),
          shift_pct: Number(wiz.shift_pct),
          lang,
        }),
      });
      const data = await resp.json();
      setPlan(data);
      setPredData(data.prediction);
      setChatHistory([{ role: 'assistant', content: data.greeting }]);
      setActiveTab('map');
      setReviewSent(false);
    } finally {
      setLoadingPlan(false);
    }
  };

  const handleGeocode = async () => {
    if (!typedLoc.trim()) return;
    setGeoErr('');
    const r = await fetch(`/api/geocode?q=${encodeURIComponent(typedLoc.trim())}`);
    const g = await r.json();
    if (g.found) {
      setWiz({ ...wiz, venue_name: typedLoc.trim(), venue_label_en: typedLoc.trim(), venue_label_te: typedLoc.trim(), venue_latlon: [g.lat, g.lon] });
      setStep(1);
    } else {
      setGeoErr(lbl('Location not found on map; pick from the catalog list below.', 'మ్యాప్‌లో కనుగొనలేకపోయాము; దిగువ జాబితా నుండి ఎంచుకోండి.'));
    }
  };

  const sendChat = async (textOverride = null) => {
    const q = (textOverride ?? chatInput).trim();
    if (!q || !plan || sendingChat) return;
    if (!textOverride) setChatInput('');
    const nextHist = [...chatHistory, { role: 'user', content: q }];
    setChatHistory(nextHist);
    setSendingChat(true);
    try {
      const resp = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: plan.session_id, query: q, lang, chat_history: nextHist }),
      });
      const data = await resp.json();
      if (data.plan_updated && data.updated_plan) {
        setPlan(data.updated_plan);
        setPredData(data.updated_plan.prediction);
      } else {
        setPlan((prev) => ({ ...prev, map_focus_mode: data.map_focus_mode, blocked_roads: data.blocked_roads }));
      }
      setChatHistory([...nextHist, { role: 'assistant', content: data.answer, badge: data.badge }]);
    } finally {
      setSendingChat(false);
    }
  };

  const resetView = async () => {
    if (!plan) return;
    const resp = await fetch(`/api/reset-view?session_id=${plan.session_id}&lang=${encodeURIComponent(lang)}`, { method: 'POST' });
    const data = await resp.json();
    setPlan(data);
    setPredData(data.prediction);
  };

  const updatePrediction = async (mins, w) => {
    setPredHorizon(mins);
    setPredWeather(w);
    if (!plan) return;
    const resp = await fetch(`/api/predict?session_id=${plan.session_id}&minutes_ahead=${mins}&weather=${w}`);
    setPredData(await resp.json());
  };

  const copyBrief = (key, text) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(''), 1800);
  };

  const handleWelcomeSubmit = async (rawText) => {
    const txt = (rawText ?? welcomeInput).trim();
    if (!txt) return;
    setWelcomeInput('');

    // If still on welcome screen, enter interactive onboarding chat
    if (!started) {
      setStarted(true);
      setOnboardMsgs([
        { role: 'user', text: txt },
        { role: 'assistant', text: lbl('Great, let’s plan your event! First, select a venue or type a location below:', 'సరే, మీ ఈవెంట్‌ను ప్లాన్ చేద్దాం! ముందుగా వేదికను ఎంచుకోండి లేదా టైప్ చేయండి:') },
      ]);
      return;
    }

    // Inside onboarding steps: typing bar above chips handles free-text input per step
    const lower = txt.toLowerCase();
    if (step === 0) {
      // Try matching catalog venue first, else geocode on map
      const catMatch = (catalog?.all_locations || []).find((l) => l.toLowerCase().includes(lower));
      if (catMatch) {
        setWiz({ ...wiz, venue_name: catMatch, venue_label_en: catMatch, venue_label_te: catMatch, venue_latlon: null });
        setStep(1);
      } else {
        const r = await fetch(`/api/geocode?q=${encodeURIComponent(txt)}`);
        const g = await r.json();
        if (g.found) {
          setWiz({ ...wiz, venue_name: txt, venue_label_en: txt, venue_label_te: txt, venue_latlon: [g.lat, g.lon] });
          setStep(1);
        } else {
          setGeoErr(lbl('Location not found on map; please pick a suggestion below.', 'మ్యాప్‌లో కనుగొనలేకపోయాము; దిగువ సూచన నుండి ఎంచుకోండి.'));
        }
      }
    } else if (step === 1) {
      setWiz({ ...wiz, event_name: txt });
      setStep(2);
    } else if (step === 2) {
      const n = parseInt(txt.replace(/[^0-9]/g, ''), 10);
      if (n >= 500) {
        setWiz({ ...wiz, attendance: n, crowd_is_exact: true });
        setStep(3);
      }
    } else if (step === 3) {
      const tm = txt.match(/\b(\d{1,2}:\d{2})\b/);
      if (tm) setWiz((prev) => ({ ...prev, start_time: tm[1] }));
      if (lower.includes('egress')) setWiz((prev) => ({ ...prev, phase: 'egress' }));
      setStep(4);
    } else if (step === 4) {
      const pct = parseInt(txt.replace(/[^0-9]/g, ''), 10);
      if (pct >= 20 && pct <= 90) setWiz((prev) => ({ ...prev, private_pct: pct }));
      setStep(5);
    }
  };

  const formatAmPm = (hhmm) => {
    const [hStr, mStr] = String(hhmm || '19:30').split(':');
    let h = parseInt(hStr, 10);
    if (Number.isNaN(h)) return hhmm;
    const ampm = h >= 12 ? 'PM' : 'AM';
    h = h % 12 || 12;
    return `${h}:${mStr || '00'} ${ampm}`;
  };

  const stepPills = isTe
    ? ['① వేదిక', '② ఈవెంట్', '③ జనసమూహం', '④ సమయం', '⑤ వాహనాలు', '⑥ సమీక్ష']
    : ['① Venue', '② Event', '③ Crowd', '④ Schedule', '⑤ Transport', '⑥ Overview'];

  return html`
    <div class=${`${plan ? 'max-w-full px-4' : 'max-w-7xl px-4'} mx-auto py-3`}>
      <!-- Top Bar -->
      <header class="flex flex-wrap items-center justify-between gap-3 mb-3 pb-2.5 border-b border-slate-200 dark:border-slate-800">
        <div class="flex items-center gap-2.5">
          <svg class="w-8 h-8 shrink-0" viewBox="0 0 64 72" fill="none" strokeLinecap="round" strokeLinejoin="round" aria-label="Indian Police Emblem">
            <defs>
              <clipPath id="ip-shield-clip">
                <path d="M12 6 C22 11 28 11 32 7 C36 11 42 11 52 6 L58 14 C52 21 52 26 53 33 C55 48 48 59 32 67 C16 59 9 48 11 33 C12 26 12 21 6 14 Z" />
              </clipPath>
            </defs>
            <!-- Subtle Indian flag tricolour bands clipped inside the shield -->
            <g clipPath="url(#ip-shield-clip)" opacity="0.9">
              <rect x="0" y="0" width="64" height="23" fill="#FF9933" />
              <rect x="0" y="23" width="64" height="24" fill="#FFFFFF" />
              <rect x="0" y="47" width="64" height="25" fill="#138808" />
            </g>
            <!-- Crisp shield outline -->
            <path d="M12 6 C22 11 28 11 32 7 C36 11 42 11 52 6 L58 14 C52 21 52 26 53 33 C55 48 48 59 32 67 C16 59 9 48 11 33 C12 26 12 21 6 14 Z" stroke="#000080" strokeWidth="2.6" />
            <path d="M12 23 H52" stroke="#000080" strokeWidth="1.8" />
            <text x="32" y="19" textAnchor="middle" fill="#000080" fontSize="9.5" fontWeight="800" fontFamily="serif">IP</text>
            <!-- Crossed arrows in Ashoka navy -->
            <path d="M21 43 L43 27 M43 43 L21 27" stroke="#000080" strokeWidth="2.2" />
            <path d="M39 27 H43 V31 M25 27 H21 V31" stroke="#000080" strokeWidth="2" />
            <text x="32" y="59" textAnchor="middle" fill="#FFFFFF" fontSize="6.2" fontWeight="800" letterSpacing="0.6">POLICE</text>
          </svg>
          <span class="text-lg font-bold tracking-tight">${lbl('Traffic Event Co-Pilot', 'ట్రాఫిక్ ఈవెంట్ కో-పైలట్')}</span>
        </div>
        <div class="flex items-center gap-3">
          <div class="inline-flex rounded-full bg-slate-200/80 dark:bg-slate-800 p-1 text-sm font-medium">
            ${['English', 'తెలుగు'].map((l) => html`
              <button key=${l} onClick=${() => setLang(l)}
                class=${`px-3.5 py-1 rounded-full transition ${lang === l ? 'bg-blue-700 text-white shadow' : 'text-slate-700 dark:text-slate-300'}`}>
                ${l}
              </button>
            `)}
          </div>
          ${plan && html`
            <button onClick=${() => { setPlan(null); setStarted(false); setOnboardMsgs([]); setStep(0); }}
              class="px-4 py-1.5 rounded-full bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-sm font-semibold hover:border-blue-500 transition">
              ${lbl('✨ New Event', '✨ కొత్త ఈవెంట్')}
            </button>
          `}
        </div>
      </header>

      <!-- INITIAL WELCOME SCREEN (Vertically & horizontally centered in viewport) -->
      ${!plan && !started && html`
        <div class="min-h-[calc(100vh-110px)] flex flex-col justify-center max-w-2xl mx-auto text-center px-2">
          <h1 class="text-3xl md:text-[2.25rem] font-bold leading-normal pb-1.5 tracking-tight mb-5 bg-gradient-to-r from-slate-900 via-blue-800 to-blue-600 dark:from-white dark:via-blue-200 dark:to-blue-400 bg-clip-text text-transparent">
            ${lbl("Let's begin planning.", 'ప్రణాళికను ప్రారంభిద్దాం.')}
          </h1>

          <form onSubmit=${(e) => { e.preventDefault(); handleWelcomeSubmit(); }}
            class="flex items-center gap-2 p-2 rounded-full bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 shadow-lg focus-within:border-blue-600 transition mb-5">
            <input value=${welcomeInput} onInput=${(e) => setWelcomeInput(e.target.value)}
              placeholder=${lbl('Ask to plan your event...', 'మీ ఈవెంట్ ప్లాన్ చేయమని అడగండి...')}
              class="flex-1 px-4 py-2.5 bg-transparent outline-none text-sm" />
            <button type="submit"
              class="px-5 py-2.5 rounded-full bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800 transition">➤</button>
          </form>

          <div class="flex flex-wrap justify-center gap-2">
            ${[
              lbl("👋 Hello, let's begin", '👋 నమస్కారం, ప్రారంభిద్దాం'),
              lbl('🏏 Plan a Stadium Match', '🏏 స్టేడియం మ్యాచ్ ప్లాన్'),
              lbl('🎵 Plan a Concert / Rally', '🎵 కచేరీ / ర్యాలీ ప్లాన్'),
            ].map((chip) => html`
              <button key=${chip} onClick=${() => handleWelcomeSubmit(chip)}
                class="px-4 py-2 rounded-full bg-white/90 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 text-xs font-semibold hover:border-blue-500 shadow-sm transition">
                ${chip}
              </button>
            `)}
          </div>
        </div>
      `}

      <!-- ONBOARDING WIZARD (After user says hello / let's begin: typing bar ABOVE, suggestion clicks BELOW) -->
      ${!plan && started && html`
        <div class="max-w-4xl mx-auto">
          <!-- 6-Stage Stepper -->
          <div class="flex flex-wrap justify-center gap-2 mb-4">
            ${stepPills.map((p, idx) => html`
              <span key=${p} class=${`px-3.5 py-1 rounded-full text-xs font-semibold border ${
                idx < step ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/40'
                : idx === step ? 'bg-blue-700 text-white border-blue-700 shadow'
                : 'bg-white/80 dark:bg-slate-800/70 text-slate-500 dark:text-slate-400 border-slate-200 dark:border-slate-700'
              }`}>${p}</span>
            `)}
          </div>

          <!-- Initial Chat Dialogue + Completed Trail with Inline Edit -->
          <div class="space-y-2.5 mb-4">
            ${onboardMsgs.map((m, i) => html`
              <div key=${i} class=${`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div class=${`px-4 py-2.5 rounded-2xl text-sm max-w-xl ${
                  m.role === 'user'
                    ? 'bg-blue-700 text-white'
                    : 'bg-white dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700 shadow-sm'
                }`}>${m.text}</div>
              </div>
            `)}
            ${step >= 1 && html`
              <div class="flex items-center justify-between gap-3 bg-white dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-2xl px-4 py-3 shadow-sm">
                <div class="text-sm"><span class="font-semibold">📍 ${lbl('Venue:', 'వేదిక:')}</span> ${isTe ? wiz.venue_label_te : wiz.venue_label_en}</div>
                <button onClick=${() => setStep(0)} class="text-xs font-semibold px-3 py-1 rounded-full border border-slate-300 dark:border-slate-600 hover:border-blue-500">${lbl('✏️ Edit', '✏️ మార్చు')}</button>
              </div>
            `}
            ${step >= 2 && html`
              <div class="flex items-center justify-between gap-3 bg-white dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-2xl px-4 py-3 shadow-sm">
                <div class="text-sm"><span class="font-semibold">🎪 ${lbl('Event:', 'ఈవెంట్:')}</span> ${wiz.event_name} (${isTe ? wiz.event_type_te : wiz.event_type})</div>
                <button onClick=${() => setStep(1)} class="text-xs font-semibold px-3 py-1 rounded-full border border-slate-300 dark:border-slate-600 hover:border-blue-500">${lbl('✏️ Edit', '✏️ మార్చు')}</button>
              </div>
            `}
            ${step >= 3 && html`
              <div class="flex items-center justify-between gap-3 bg-white dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-2xl px-4 py-3 shadow-sm">
                <div class="text-sm"><span class="font-semibold">👥 ${lbl('Crowd:', 'హాజరు:')}</span> ${Number(wiz.attendance).toLocaleString()} <i>(${wiz.crowd_is_exact ? lbl('Exact', 'ఖచ్చితమైన సంఖ్య') : 'ASSUMED'})</i></div>
                <button onClick=${() => setStep(2)} class="text-xs font-semibold px-3 py-1 rounded-full border border-slate-300 dark:border-slate-600 hover:border-blue-500">${lbl('✏️ Edit', '✏️ మార్చు')}</button>
              </div>
            `}
            ${step >= 4 && html`
              <div class="flex items-center justify-between gap-3 bg-white dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-2xl px-4 py-3 shadow-sm">
                <div class="text-sm"><span class="font-semibold">📅 ${lbl('Schedule:', 'సమయం:')}</span> ${wiz.event_date} · ${formatAmPm(wiz.start_time)} – ${formatAmPm(wiz.end_time)} · ${lbl('Before & After Event Plan', 'ఈవెంట్ ముందు & తర్వాత ప్రణాళిక')}</div>
                <button onClick=${() => setStep(3)} class="text-xs font-semibold px-3 py-1 rounded-full border border-slate-300 dark:border-slate-600 hover:border-blue-500">${lbl('✏️ Edit', '✏️ మార్చు')}</button>
              </div>
            `}
            ${step >= 5 && html`
              <div class="flex items-center justify-between gap-3 bg-white dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-2xl px-4 py-3 shadow-sm">
                <div class="text-sm"><span class="font-semibold">🚗 ${lbl('Vehicle Mix:', 'వాహన మిశ్రమం:')}</span> ${wiz.private_pct}% private · ${wiz.shift_pct}% metro shift</div>
                <button onClick=${() => setStep(4)} class="text-xs font-semibold px-3 py-1 rounded-full border border-slate-300 dark:border-slate-600 hover:border-blue-500">${lbl('✏️ Edit', '✏️ మార్చు')}</button>
              </div>
            `}
          </div>

          <!-- Typing Bar ABOVE Suggestion Clicks -->
          ${step < 5 && html`
            <div class="mb-3">
              <form onSubmit=${(e) => { e.preventDefault(); handleWelcomeSubmit(); }}
                class="flex items-center gap-2 p-2 rounded-2xl bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 shadow-sm focus-within:border-blue-600">
                <input value=${welcomeInput} onInput=${(e) => { setWelcomeInput(e.target.value); setGeoErr(''); }}
                  placeholder=${
                    step === 0 ? lbl('Type any place in Telangana / Hyderabad (live map suggestions)...', 'తెలంగాణలో ఏ ప్రాంతమైనా టైప్ చేయండి...')
                    : step === 1 ? lbl('Type a custom event name (or click a suggestion below)...', 'ఈవెంట్ పేరు టైప్ చేయండి లేదా దిగువ క్లిక్ చేయండి...')
                    : step === 2 ? lbl('Type exact crowd number (or click a tier below)...', 'ఖచ్చితమైన సంఖ్య టైప్ చేయండి లేదా దిగువ క్లిక్ చేయండి...')
                    : step === 3 ? lbl('Type start time like 19:30 (or click a slot below)...', 'సమయం టైప్ చేయండి లేదా దిగువ క్లిక్ చేయండి...')
                    : lbl('Type private vehicle % (20-90) or click a preset below...', 'స్వంత వాహన % టైప్ చేయండి లేదా దిగువ క్లిక్ చేయండి...')
                  }
                  class="flex-1 px-3 py-2 bg-transparent outline-none text-sm" />
                <button type="submit"
                  class="px-4 py-2 rounded-xl bg-blue-700 text-white text-xs font-semibold hover:bg-blue-800">➤</button>
              </form>
              ${step === 0 && locSuggestions.length > 0 && html`
                <div class="mt-1.5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-lg divide-y divide-slate-100 dark:divide-slate-800 overflow-hidden">
                  ${locSuggestions.map((s, idx) => html`
                    <button key=${idx} type="button" onClick=${() => {
                      setWiz({
                        ...wiz,
                        venue_name: s.short_name,
                        venue_label_en: s.short_name,
                        venue_label_te: s.short_name,
                        venue_latlon: s.source === 'catalog' ? null : [s.lat, s.lon],
                      });
                      setWelcomeInput('');
                      setTypedLoc('');
                      setLocSuggestions([]);
                      setStep(1);
                    }}
                      class="w-full text-left px-4 py-2.5 hover:bg-blue-50 dark:hover:bg-slate-800 flex items-center justify-between gap-2 text-xs">
                      <span>📍 <b>${s.short_name}</b> <span class="text-slate-500">${s.label !== s.short_name ? `— ${s.label}` : ''}</span></span>
                      <span class="text-[10px] px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-500">${s.source === 'catalog' ? 'Verified' : 'Map'}</span>
                    </button>
                  `)}
                </div>
              `}
            </div>
          `}

          <!-- Active Step Card (Suggestion Clicks BELOW typing bar) -->
          <div class="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 shadow-md">
            ${step === 0 && catalog && html`
              <h2 class="text-base font-semibold mb-4">${lbl('Step 1 of 5: Select a venue or type an exact Hyderabad map location', 'దశ 1 / 5: వేదికను ఎంచుకోండి లేదా ఖచ్చితమైన ప్రాంతాన్ని టైప్ చేయండి')}</h2>
              <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4">
                ${catalog.venues.map((v) => html`
                  <button key=${v.catalog_key} onClick=${() => {
                    setWiz({ ...wiz, venue_name: v.catalog_key, venue_label_en: v.en, venue_label_te: v.te, venue_latlon: null });
                    setStep(1);
                  }}
                    class="text-left p-4 rounded-xl border border-blue-200/70 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/70 hover:border-blue-600 hover:shadow-md transition">
                    <div class="font-semibold text-sm">${v.icon} ${isTe ? v.te : v.en}</div>
                    <div class="text-xs text-slate-500 dark:text-slate-400 mt-1">${isTe ? v.sub_te : v.sub_en}</div>
                  </button>
                `)}
              </div>
              <button onClick=${() => setShowCustomLoc(!showCustomLoc)} class="text-sm font-medium text-blue-700 dark:text-blue-400 hover:underline">
                ${lbl('🔍 Type exact location / search Hyderabad map', '🔍 ఖచ్చితమైన ప్రాంతాన్ని టైప్ చేయండి')}
              </button>
              ${showCustomLoc && html`
                <div class="mt-3 p-4 rounded-xl bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700 space-y-3">
                  <div class="flex gap-2">
                    <input value=${typedLoc} onInput=${(e) => setTypedLoc(e.target.value)}
                      placeholder="e.g. Charminar, Mindspace Madhapur..."
                      class="flex-1 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-sm" />
                    <button onClick=${handleGeocode} class="px-4 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold">${lbl('Find on Map →', 'మ్యాప్‌లో గుర్తించండి →')}</button>
                  </div>
                  ${geoErr && html`<div class="text-xs text-amber-600">${geoErr}</div>`}
                  <select onChange=${(e) => {
                    setWiz({ ...wiz, venue_name: e.target.value, venue_label_en: e.target.value, venue_label_te: e.target.value, venue_latlon: null });
                    setStep(1);
                  }} class="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-sm">
                    <option value="">${lbl('Or choose from full Hyderabad catalog...', 'లేదా జాబితా నుండి ఎంచుకోండి...')}</option>
                    ${catalog.all_locations.map((loc) => html`<option key=${loc} value=${loc}>${loc}</option>`)}
                  </select>
                </div>
              `}
            `}

            ${step === 1 && catalog && html`
              <h2 class="text-base font-semibold mb-4">${lbl('Step 2 of 5: What kind of event is this?', 'దశ 2 / 5: ఇది ఏ రకమైన ఈవెంట్?')}</h2>
              <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
                ${catalog.event_types.map((et) => html`
                  <button key=${et.en} onClick=${() => {
                    setWiz({ ...wiz, event_type: et.en, event_type_te: et.te, event_name: isTe ? et.name_te : et.name_en });
                    setStep(2);
                  }}
                    class="p-3.5 rounded-xl border border-blue-200/70 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/70 hover:border-blue-600 hover:shadow-md text-sm font-semibold transition">
                    ${et.icon} ${isTe ? et.te : et.en}
                  </button>
                `)}
              </div>
              <div class="flex gap-2">
                <input value=${customEv} onInput=${(e) => setCustomEv(e.target.value)}
                  placeholder=${lbl('Or type custom event name...', 'ప్రత్యేక ఈవెంట్ పేరు టైప్ చేయండి...')}
                  class="flex-1 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-sm" />
                <button onClick=${() => { if (customEv.trim()) setWiz({ ...wiz, event_name: customEv.trim() }); setStep(2); }}
                  class="px-4 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold">${lbl('Continue →', 'కొనసాగండి →')}</button>
              </div>
            `}

            ${step === 2 && catalog && html`
              <h2 class="text-base font-semibold mb-4">${lbl('Step 3 of 5: Tap an estimated crowd tier or enter exact attendance', 'దశ 3 / 5: జనసమూహ స్థాయిని ఎంచుకోండి లేదా ఖచ్చితమైన సంఖ్యను నమోదు చేయండి')}</h2>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-4">
                ${catalog.crowd_tiers.map((t) => html`
                  <button key=${t.val} onClick=${() => {
                    setWiz({ ...wiz, attendance: t.val, crowd_is_exact: false });
                    setStep(3);
                  }}
                    class="p-4 rounded-xl border border-blue-200/70 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/70 hover:border-blue-600 hover:shadow-md text-left font-semibold text-sm transition">
                    ${t.icon} ${isTe ? t.te : t.en}
                  </button>
                `)}
              </div>
              <div class="flex items-center gap-2">
                <input type="number" min="1000" max="150000" value=${exactCrowd} onInput=${(e) => setExactCrowd(e.target.value)}
                  class="w-44 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-sm" />
                <button onClick=${() => { setWiz({ ...wiz, attendance: Number(exactCrowd), crowd_is_exact: true }); setStep(3); }}
                  class="px-4 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold">${lbl('Use Exact Count →', 'ఖచ్చితమైన సంఖ్యను ఉపయోగించండి →')}</button>
              </div>
            `}

            ${step === 3 && html`
              <h2 class="text-base font-semibold mb-4">${lbl('Step 4 of 5: Pick event date, start time, and end time (generates both Before & After Event plans)', 'దశ 4 / 5: తేదీ, ప్రారంభ సమయం మరియు ముగింపు సమయం ఎంచుకోండి')}</h2>
              <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
                ${[
                  ['🌙 7:30 PM – 10:30 PM', '🌙 7:30 PM – 10:30 PM', '19:30', '22:30'],
                  ['☀️ 3:30 PM – 7:00 PM', '☀️ 3:30 PM – 7:00 PM', '15:30', '19:00'],
                  ['🌆 5:00 PM – 9:00 PM', '🌆 5:00 PM – 9:00 PM', '17:00', '21:00'],
                  ['🌅 6:30 AM – 10:00 AM', '🌅 6:30 AM – 10:00 AM', '06:30', '10:00'],
                ].map(([en, te, sTm, eTm]) => html`
                  <button key=${en} onClick=${() => { setWiz({ ...wiz, start_time: sTm, end_time: eTm }); setStep(4); }}
                    class="p-3.5 rounded-xl border border-blue-200/70 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/70 hover:border-blue-600 text-sm font-semibold">
                    ${isTe ? te : en}
                  </button>
                `)}
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
                <div>
                  <label class="block text-xs font-medium mb-1">${lbl('Date (today or future)', 'తేదీ')}</label>
                  <input type="date" min=${todayISO()} value=${wiz.event_date} onInput=${(e) => setWiz({ ...wiz, event_date: e.target.value })}
                    class="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-sm" />
                </div>
                <div>
                  <label class="block text-xs font-medium mb-1">${lbl('Start Time (AM / PM)', 'ప్రారంభ సమయం')}</label>
                  <input type="time" value=${wiz.start_time} onInput=${(e) => setWiz({ ...wiz, start_time: e.target.value })}
                    class="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-sm" />
                </div>
                <div>
                  <label class="block text-xs font-medium mb-1">${lbl('End Time (AM / PM)', 'ముగింపు సమయం')}</label>
                  <input type="time" value=${wiz.end_time} onInput=${(e) => setWiz({ ...wiz, end_time: e.target.value })}
                    class="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 text-sm" />
                </div>
                <button onClick=${() => setStep(4)} class="px-4 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold">${lbl('Continue →', 'కొనసాగండి →')}</button>
              </div>
            `}

            ${step === 4 && catalog && html`
              <h2 class="text-base font-semibold mb-4">${lbl('Step 5 of 5: Adjust vehicle mix or pick a preset', 'దశ 5 / 5: వాహనాల మిశ్రమాన్ని మార్చండి లేదా ఎంచుకోండి')}</h2>
              <!-- Always-visible sliders ABOVE the 3 preset boxes -->
              <div class="grid grid-cols-1 sm:grid-cols-3 gap-4 items-center p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 mb-4">
                <div>
                  <div class="text-xs font-semibold mb-1">${lbl('Private / Hired Vehicles:', 'స్వంత వాహనాలు:')} <b class="text-blue-700 dark:text-blue-400">${wiz.private_pct}%</b></div>
                  <input type="range" min="20" max="90" value=${wiz.private_pct} onInput=${(e) => setWiz({ ...wiz, private_pct: Number(e.target.value) })} class="w-full" />
                </div>
                <div>
                  <div class="text-xs font-semibold mb-1">${lbl('Metro Shift (What-if):', 'మెట్రో మళ్లింపు:')} <b class="text-blue-700 dark:text-blue-400">${wiz.shift_pct}%</b></div>
                  <input type="range" min="0" max="40" value=${wiz.shift_pct} onInput=${(e) => setWiz({ ...wiz, shift_pct: Number(e.target.value) })} class="w-full" />
                </div>
                <button onClick=${() => setStep(5)} class="px-4 py-2.5 rounded-xl bg-blue-700 text-white text-sm font-semibold">${lbl('Continue to Overview →', 'సమీక్షకు వెళ్లండి →')}</button>
              </div>

              <!-- 3 Preset Boxes BELOW the sliders -->
              <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                ${catalog.transport_presets.map((tp) => html`
                  <button key=${tp.en} onClick=${() => {
                    setWiz({ ...wiz, private_pct: tp.private_pct, shift_pct: tp.shift_pct });
                    setStep(5);
                  }}
                    class="p-4 rounded-xl border border-blue-200/70 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/70 hover:border-blue-600 text-sm font-semibold">
                    ${tp.icon} ${isTe ? tp.te : tp.en}
                  </button>
                `)}
              </div>
            `}

            ${step === 5 && html`
              <h2 class="text-lg font-bold mb-3">${lbl('📋 Selected Event Overview', '📋 ఎంచుకున్న వివరాల సమీక్ష')}</h2>
              <button disabled=${loadingPlan} onClick=${generatePlan}
                class="w-full py-3.5 rounded-xl bg-gradient-to-r from-blue-900 to-blue-600 text-white font-bold shadow-lg hover:opacity-95 transition">
                ${loadingPlan ? lbl('⏳ Generating AI Traffic Plan...', '⏳ ప్రణాళిక రూపొందించబడుతోంది...') : lbl('▶ Proceed & Create Traffic Plan', '▶ కొనసాగండి & ట్రాఫిక్ ప్రణాళిక రూపొందించండి')}
              </button>
            `}
          </div>
        </div>
      `}

      <!-- FULL-PAGE SPLIT WORKSPACE: LEFT CHATBOT + RIGHT FULL-PAGE MAP -->
      ${plan && html`
        <div class="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <!-- LEFT: AI CO-PILOT CHAT -->
          <div class="lg:col-span-4 flex flex-col bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm h-[calc(100vh-88px)] min-h-[620px]">
            <div class="flex items-center justify-between mb-3">
              <h2 class="font-bold text-base">${lbl('💬 AI Co-Pilot Chat', '💬 ఏఐ కో-పైలట్ చాట్')}</h2>
            </div>

            <div class="grid grid-cols-2 gap-2 mb-3">
              ${[
                ['🚨 ' + lbl('Bottlenecks', 'రద్దీ కేంద్రాలు'), lbl('What are the critical bottlenecks?', 'కీలక రద్దీ కేంద్రాలు ఏవి?')],
                ['🔀 ' + lbl('Diversions', 'మళ్లింపులు'), lbl('Explain the diversion scheme', 'ట్రాఫిక్ మళ్లింపు మార్గాలను వివరించండి')],
                ['🚑 ' + lbl('Hospital Route', 'ఆసుపత్రి మార్గం'), lbl('Show route to nearest hospital', 'సమీప ఆసుపత్రి మార్గాన్ని చూపండి')],
                ['👮 ' + lbl('Deployment', 'సిబ్బంది'), lbl('What is the recommended police deployment?', 'పోలీసు సిబ్బంది మోహరింపు ఏమిటి?')],
              ].map(([btnLbl, qTxt]) => html`
                <button key=${btnLbl} onClick=${() => sendChat(qTxt)}
                  class="px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold hover:border-blue-500 transition text-left truncate">
                  ${btnLbl}
                </button>
              `)}
            </div>

            <div class="flex-1 overflow-y-auto space-y-3 pr-1 mb-3">
              ${chatHistory.map((m, i) => html`
                <div key=${i} class=${`p-3 rounded-2xl text-sm ${
                  m.role === 'user'
                    ? 'bg-blue-700 text-white ml-8'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-slate-100 mr-4'
                }`}>
                  <div class="prose prose-sm dark:prose-invert max-w-none" dangerouslySetInnerHTML=${{ __html: marked.parse(m.content || '') }}></div>
                  ${m.badge && html`<div class="text-[11px] opacity-75 mt-1.5 font-medium">${m.badge}</div>`}
                </div>
              `)}
              ${sendingChat && html`<div class="text-xs text-slate-500 italic px-2">${lbl('Co-Pilot is running tools...', 'కో-పైలట్ సమాచారం సేకరిస్తోంది...')}</div>`}
            </div>

            <form onSubmit=${(e) => { e.preventDefault(); sendChat(); }} class="flex gap-2">
              <input value=${chatInput} onInput=${(e) => setChatInput(e.target.value)}
                placeholder=${lbl('Ask about bottlenecks, road blocks, hospital route...', 'ఏదైనా అడగండి...')}
                class="flex-1 px-3.5 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-sm" />
              <button type="submit" disabled=${sendingChat}
                class="px-4 py-2.5 rounded-xl bg-blue-700 text-white font-bold text-sm hover:bg-blue-800">➤</button>
            </form>
          </div>

          <!-- RIGHT: FULL-PAGE MAP, PREDICTIONS, 12-SECTION PLAN -->
          <div class="lg:col-span-8 space-y-3 overflow-y-auto h-[calc(100vh-88px)] pr-1">
            <!-- Before vs After Impact Strip -->
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div class="p-3.5 rounded-2xl bg-emerald-500/10 border border-emerald-500/30">
                <div class="text-xs font-semibold text-emerald-700 dark:text-emerald-300">${lbl('Gridlock Relieved', 'తగ్గిన రద్దీ రోడ్లు')}</div>
                <div class="text-xl font-bold mt-0.5">${plan.impact.roads_relieved} <span class="text-xs font-normal">${lbl('fewer over cap', 'తక్కువ రోడ్లు')}</span></div>
              </div>
              <div class="p-3.5 rounded-2xl bg-blue-500/10 border border-blue-500/30">
                <div class="text-xs font-semibold text-blue-700 dark:text-blue-300">${lbl('Ambulance Time Saved', 'అంబులెన్స్ ఆదా సమయం')}</div>
                <div class="text-xl font-bold mt-0.5">${plan.impact.ambulance_saved_min} min <span class="text-xs font-normal">(${plan.impact.free_min}m vs ${plan.impact.unprotected_min}m)</span></div>
              </div>
              <div class="p-3.5 rounded-2xl bg-amber-500/10 border border-amber-500/30">
                <div class="text-xs font-semibold text-amber-700 dark:text-amber-300">${lbl('Off-Road Transit (ASSUMED)', 'మెట్రో / నడక ద్వారా')}</div>
                <div class="text-xl font-bold mt-0.5">${plan.impact.off_road_people.toLocaleString()}</div>
              </div>
            </div>

            <!-- 4 KPI Metrics + Reliability -->
            <div class="grid grid-cols-2 sm:grid-cols-5 gap-2.5 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-3.5 shadow-sm">
              <div><div class="text-[11px] text-slate-500">${lbl('Vehicles', 'వాహనాలు')}</div><div class="font-bold text-base">${plan.metrics.total_vehicles.toLocaleString()}</div></div>
              <div><div class="text-[11px] text-slate-500">${lbl('Peak PCU/h', 'పీక్ PCU/గంట')}</div><div class="font-bold text-base">${plan.metrics.peak_hourly_pcu.toLocaleString()}</div></div>
              <div><div class="text-[11px] text-slate-500">${lbl('Max V/C', 'గరిష్ట V/C')}</div><div class="font-bold text-base">${plan.metrics.max_vc} <span class="text-xs text-emerald-600">(${plan.metrics.vc_delta})</span></div></div>
              <div><div class="text-[11px] text-slate-500">${lbl('Over Cap', 'రద్దీ రోడ్లు')}</div><div class="font-bold text-base">${plan.metrics.congested}</div></div>
              <div><div class="text-[11px] text-slate-500">${lbl('Reliability (ASSUMED)', 'విశ్వసనీయత')}</div><div class="font-bold text-base text-blue-700 dark:text-blue-400">${plan.confidence.overall_pct}% (${plan.confidence.passed}/6)</div></div>
            </div>

            <!-- Tabs -->
            <div class="flex flex-wrap gap-2">
              ${[
                ['map', lbl('🗺️ Map & Predictions', '🗺️ మ్యాప్ & అంచనాలు')],
                ['plan', lbl('📋 12-Section Plan & PDF', '📋 ప్రణాళిక & PDF')],
                ['ops', lbl('🚦 Signals & Reliability', '🚦 సిగ్నల్స్ & తనిఖీలు')],
                ...(plan.show_post_review ? [['review', lbl('📝 Post-Event Review', '📝 సమీక్ష')]] : []),
              ].map(([id, title]) => html`
                <button key=${id} onClick=${() => setActiveTab(id)}
                  class=${`px-4 py-1.5 rounded-full text-xs font-semibold transition ${
                    activeTab === id ? 'bg-blue-700 text-white shadow' : 'bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700'
                  }`}>${title}</button>
              `)}
            </div>

            ${activeTab === 'map' && html`
              <div class="space-y-4">
                ${(plan.map_focus_mode !== 'all' || (plan.blocked_roads && plan.blocked_roads.length > 0)) && html`
                  <div class="flex items-center justify-between bg-amber-500/15 border border-amber-500/40 rounded-xl px-4 py-2 text-xs font-semibold">
                    <span>
                      ${plan.map_focus_mode !== 'all' ? `Focused on: ${plan.map_focus_mode.toUpperCase()} ` : ''}
                      ${plan.blocked_roads?.length ? `Blocked: ${plan.blocked_roads.join(', ')}` : ''}
                    </span>
                    <button onClick=${resetView} class="px-3 py-1 rounded-lg bg-amber-600 text-white">${lbl('🔄 Reset Map / Blocks', '🔄 మ్యాప్ రీసెట్')}</button>
                  </div>
                `}

                <div class="flex flex-wrap items-center justify-between gap-2">
                  <label class="inline-flex items-center gap-2 text-xs font-semibold cursor-pointer">
                    <input type="checkbox" checked=${showSignals} onChange=${(e) => setShowSignals(e.target.checked)} />
                    ${lbl('🚦 Show Traffic Signals', '🚦 ట్రాఫిక్ సిగ్నల్స్ చూపండి')}
                  </label>
                  <div class="flex flex-wrap gap-2 text-[11px] font-medium text-slate-600 dark:text-slate-300">
                    <span>🔴 ${lbl('Jam', 'రద్దీ')}</span>
                    <span>🟠 ${lbl('Busy', 'బిజీ')}</span>
                    <span>🟢 ${lbl('Smooth', 'సాధారణం')}</span>
                    <span>🟣 ${lbl('Hospital Route', 'ఆసుపత్రి మార్గం')}</span>
                    <span>🔵 ${lbl('Diversion', 'మళ్లింపు')}</span>
                    <span>🟢 ${lbl('Parking', 'పార్కింగ్')}</span>
                  </div>
                </div>

                <${TrafficMap} mapData=${plan.map_data} focusMode=${plan.map_focus_mode} showSignals=${showSignals} />

                <!-- AI Prediction Panel -->
                <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm">
                  <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
                    <h3 class="font-bold text-sm">${lbl('🤖 AI Traffic Prediction (ASSUMED)', '🤖 AI ట్రాఫిక్ అంచనా (ASSUMED)')}</h3>
                    <div class="flex items-center gap-2">
                      ${[15, 30, 60].map((m) => html`
                        <button key=${m} onClick=${() => updatePrediction(m, predWeather)}
                          class=${`px-2.5 py-1 rounded-lg text-xs font-semibold ${predHorizon === m ? 'bg-blue-700 text-white' : 'bg-slate-100 dark:bg-slate-800'}`}>+${m}m</button>
                      `)}
                      <select value=${predWeather} onChange=${(e) => updatePrediction(predHorizon, e.target.value)}
                        class="px-2 py-1 rounded-lg text-xs border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800">
                        <option value="clear">Clear</option>
                        <option value="rain">Rain</option>
                        <option value="fog">Fog</option>
                      </select>
                    </div>
                  </div>
                  <div class="overflow-x-auto">
                    <table class="w-full text-xs text-left">
                      <thead class="border-b border-slate-200 dark:border-slate-700 text-slate-500">
                        <tr><th class="py-1.5">${lbl('Road / Landmark', 'రోడ్డు / ప్రాంతం')}</th><th>${lbl('Now', 'ఇప్పుడు')}</th><th>+${predHorizon}m</th><th>${lbl('Congestion Level', 'రద్దీ స్థాయి')}</th></tr>
                      </thead>
                      <tbody>
                        ${(predData?.rows || []).map((r) => html`
                          <tr key=${r.location} class="border-b border-slate-100 dark:border-slate-800">
                            <td class="py-1.5 font-semibold">${r.location}</td>
                            <td>${isTe ? r.now_te : r.now_en}</td>
                            <td>${isTe ? r.pred_te : r.pred_en}</td>
                            <td>${r.vc_now} → <b>${r.vc_pred}</b></td>
                          </tr>
                        `)}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            `}

            ${activeTab === 'plan' && html`
              <div class="space-y-4 pb-6">
                <!-- Download & Raw Toggle Row -->
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <div class="flex flex-wrap gap-2">
                    <a href=${`/api/pdf?session_id=${plan.session_id}`} target="_blank"
                      class="px-4 py-2 rounded-xl bg-blue-700 text-white text-xs font-bold shadow hover:bg-blue-800">
                      ${lbl('📄 Download Official PDF Brief', '📄 అధికారిక PDF డౌన్‌లోడ్')}
                    </a>
                    <button onClick=${() => {
                      const blob = new Blob([plan.report_md], { type: 'text/markdown' });
                      const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
                      a.download = `traffic_plan_${plan.params.event_name}.md`; a.click();
                    }} class="px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-semibold">
                      ${lbl('⬇️ Save Text Report', '⬇️ నివేదిక సేవ్')}
                    </button>
                  </div>
                  <button onClick=${() => setShowRawReport(!showRawReport)}
                    class="px-3 py-1.5 rounded-xl bg-slate-100 dark:bg-slate-800 text-xs font-semibold">
                    ${showRawReport ? lbl('📊 Show Visual Summary', '📊 సులభ సారాంశం చూడండి') : lbl('🔢 Show Raw Technical Numbers', '🔢 సాంకేతిక సంఖ్యలు చూడండి')}
                  </button>
                </div>

                ${showRawReport ? html`
                  <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 prose prose-sm dark:prose-invert max-w-none"
                    dangerouslySetInnerHTML=${{ __html: marked.parse(plan.report_md || '') }}></div>
                ` : html`
                  <!-- 1. Plain Summary (Both Before Event & After Event) -->
                  <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm space-y-2.5">
                    <h3 class="font-bold text-sm">1. ${lbl('Unified Before-Event & After-Event Traffic Plan', 'ఈవెంట్ ముందు & తర్వాత ట్రాఫిక్ ప్రణాళిక')}</h3>
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      <div class="p-3 rounded-xl bg-blue-500/10 border border-blue-500/25">
                        <div class="font-bold text-blue-800 dark:text-blue-300 mb-1">🟢 ${lbl(`Before Event Start (${formatAmPm(plan.params.start_time)})`, `ఈవెంట్ ముందు (${formatAmPm(plan.params.start_time)})`)}</div>
                        <p class="text-slate-700 dark:text-slate-300 leading-relaxed">
                          ${lbl(
                            `~${plan.metrics.total_vehicles.toLocaleString()} arriving vehicles. Managed routing relieves ${plan.impact.roads_relieved} roads from gridlock.`,
                            `సుమారు ${plan.metrics.total_vehicles.toLocaleString()} వాహనాలు వస్తాయి. ${plan.impact.roads_relieved} రోడ్లపై రద్దీ తగ్గుతుంది.`
                          )}
                        </p>
                      </div>
                      ${plan.egress_summary && html`
                        <div class="p-3 rounded-xl bg-amber-500/10 border border-amber-500/25">
                          <div class="font-bold text-amber-800 dark:text-amber-300 mb-1">🟠 ${lbl(`After Event Ends (${formatAmPm(plan.egress_summary.end_time)})`, `ఈవెంట్ తర్వాత (${formatAmPm(plan.egress_summary.end_time)})`)}</div>
                          <p class="text-slate-700 dark:text-slate-300 leading-relaxed">
                            ${lbl(
                              `~${plan.egress_summary.total_vehicles.toLocaleString()} exiting vehicles (${plan.egress_summary.congested} roads busy). Watch ${plan.egress_summary.top_roads.slice(0, 3).join(', ') || 'venue exits'} closely.`,
                              `సుమారు ${plan.egress_summary.total_vehicles.toLocaleString()} వాహనాలు బయటకు వస్తాయి (${plan.egress_summary.congested} రద్దీ రోడ్లు).`
                            )}
                          </p>
                        </div>
                      `}
                    </div>
                  </div>

                  <!-- 2. Top Congested Roads -->
                  <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm">
                    <h3 class="font-bold text-sm mb-2.5">2. ${lbl('Roads Most Likely to Jam (Watch Closely)', 'ఎక్కువ రద్దీ ఏర్పడే రోడ్లు')}</h3>
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      ${(plan.hotspots || []).slice(0, 6).map((h) => {
                        const b = vcBadge(h.vc);
                        return html`
                          <div key=${h.street} class="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700 text-xs">
                            <div class="flex items-center justify-between gap-2 mb-1">
                              <span class="font-bold truncate">${h.street}</span>
                              <span class=${`px-2 py-0.5 rounded-full text-[11px] font-semibold border ${b.cls}`}>${b.txt}</span>
                            </div>
                            <div class="text-slate-500 dark:text-slate-400">${lbl('Traffic coming from:', 'వచ్చే మార్గం:')} ${h.fed_by || lbl('Main approach', 'ప్రధాన మార్గం')}</div>
                          </div>
                        `;
                      })}
                    </div>
                  </div>

                  <!-- 3. Step-by-Step Timeline & 4. Road Closures -->
                  <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm">
                      <h3 class="font-bold text-sm mb-2.5">3. ${lbl('When to Act (Step-by-Step Timeline)', 'ఎప్పుడు ఏ చర్య తీసుకోవాలి')}</h3>
                      <div class="space-y-2 text-xs">
                        ${(plan.staged_timeline || []).map((t) => html`
                          <div key=${t.time} class="flex gap-2.5">
                            <span class="font-bold text-blue-700 dark:text-blue-400 whitespace-nowrap">${t.time}</span>
                            <span class="text-slate-600 dark:text-slate-300">${isTe ? t.action_te : t.action_en}</span>
                          </div>
                        `)}
                      </div>
                    </div>

                    <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm">
                      <h3 class="font-bold text-sm mb-2.5">4. ${lbl('Roads to Close Temporarily', 'తాత్కాలికంగా మూసివేయాల్సిన రోడ్లు')}</h3>
                      ${(plan.closures || []).length === 0
                        ? html`<p class="text-xs text-emerald-600 font-medium">${lbl('✅ No full road closures needed; diversions are enough.', '✅ పూర్తి రోడ్డు మూసివేతలు అవసరం లేదు; మళ్లింపులు సరిపోతాయి.')}</p>`
                        : html`<div class="space-y-2 text-xs">
                            ${plan.closures.map((cl) => html`
                              <div key=${cl.street} class="p-2.5 rounded-xl bg-red-500/10 border border-red-500/25">
                                <div class="font-bold text-red-700 dark:text-red-300">⛔ ${cl.street} (${cl.window})</div>
                                <div class="text-slate-600 dark:text-slate-300 mt-0.5">${isTe ? cl.reason_te : cl.reason_en}</div>
                              </div>
                            `)}
                          </div>`
                      }
                    </div>
                  </div>

                  <!-- 5. Barricades & Police Officers + 6. Diversions -->
                  <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm">
                      <h3 class="font-bold text-sm mb-2">5. ${lbl('Barricades & Police Deployment (ASSUMED)', 'బారికేడ్లు & పోలీసు సిబ్బంది (ASSUMED)')}</h3>
                      <div class="text-xs font-semibold text-blue-700 dark:text-blue-400 mb-2">
                        👮 ${lbl(`Estimated Officers Needed: ~${plan.total_officers}`, `అంచనా సిబ్బంది: ~${plan.total_officers}`)}
                      </div>
                      <div class="space-y-1.5 text-xs">
                        ${(plan.barricades || []).map((b) => html`
                          <div key=${b.location} class="p-2 rounded-lg bg-slate-50 dark:bg-slate-800/70">
                            <b>🚧 ${b.location}</b> — ${isTe ? b.type_te : b.type_en} <i>(${b.deploy_at})</i>
                          </div>
                        `)}
                      </div>
                    </div>

                    <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm">
                      <h3 class="font-bold text-sm mb-2">6. ${lbl('Alternate Diversion Routes', 'ప్రత్యామ్నాయ మళ్లింపు మార్గాలు')}</h3>
                      ${(plan.map_data?.diversions || []).length === 0
                        ? html`<p class="text-xs text-slate-500">${lbl('Use outer ring/arterial roads; no extra detours active.', 'ప్రధాన రింగ్ రోడ్లను ఉపయోగించండి.')}</p>`
                        : html`<div class="space-y-1.5 text-xs">
                            ${plan.map_data.diversions.map((d) => html`
                              <div key=${d.name} class="p-2 rounded-lg bg-blue-500/10 border border-blue-500/20">
                                <b>🔀 ${lbl('Divert around', 'మళ్లింపు:')} ${d.name}</b> — ${lbl(`adds only ~${Math.round(d.extra_s / 60 * 10) / 10} min`, `సుమారు +${Math.round(d.extra_s / 60 * 10) / 10} నిమిషాలు`)}
                              </div>
                            `)}
                          </div>`
                      }
                    </div>
                  </div>

                  <!-- 7. Emergency Ambulance & Fire + 8. Traffic Signals -->
                  <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm text-xs">
                      <h3 class="font-bold text-sm mb-2">7. ${lbl('Ambulance & Fire Emergency Access', 'అంబులెన్స్ & ఫైర్ అత్యవసర మార్గం')}</h3>
                      ${plan.map_data?.corridor ? html`
                        <p class="text-slate-600 dark:text-slate-300 leading-relaxed">
                          ${lbl(
                            `Keep the purple Hospital Corridor clear at all times. If clear, ambulances reach the hospital in ${plan.map_data.corridor.free_min} min (instead of ${plan.map_data.corridor.unprotected_min} min in traffic). Keep outer bypass roads open for Fire engines.`,
                            `అత్యవసర ఆసుపత్రి కారిడార్‌ను ఎల్లప్పుడూ క్లియర్‌గా ఉంచండి. క్లియర్‌గా ఉంటే ${plan.map_data.corridor.free_min} నిమిషాల్లో ఆసుపత్రికి చేరుకోవచ్చు.`
                          )}
                        </p>
                      ` : html`<p class="text-slate-500">${lbl('No hospital corridor within 12 km.', '12 కి.మీ లోపు ఆసుపత్రి కారిడార్ లేదు.')}</p>`}
                    </div>

                    <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm text-xs">
                      <h3 class="font-bold text-sm mb-2">8. ${lbl('Traffic Signal Changes (ASSUMED)', 'ట్రాఫిక్ సిగ్నల్ మార్పులు')}</h3>
                      <div class="space-y-1.5">
                        ${(plan.signals || []).slice(0, 4).map((s) => html`
                          <div key=${s.name} class="p-2 rounded-lg bg-slate-50 dark:bg-slate-800/70">
                            <b>🚦 ${s.name}:</b> ${isTe ? s.action_te : s.action_en}
                          </div>
                        `)}
                      </div>
                    </div>
                  </div>

                  <!-- 9. Pedestrian Exit Plan & 10. Next 30-Min Forecast -->
                  <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm text-xs">
                      <h3 class="font-bold text-sm mb-2">9. ${lbl('Crowd & Gate Exit Plan (ASSUMED)', 'ప్రేక్షకుల నిష్క్రమణ ప్రణాళిక')}</h3>
                      <div class="mb-2 font-semibold ${plan.pedestrian?.crush_risk ? 'text-red-600' : 'text-emerald-600'}">
                        ${plan.pedestrian?.crush_risk ? lbl('⚠️ High crowd density — stagger gates strictly', '⚠️ ఎక్కువ రద్దీ — గేట్లను క్రమంగా తెరవండి') : lbl('✅ Safe exit flow expected with staggered gates', '✅ గేట్ల వారీగా సురక్షిత నిష్క్రమణ')}
                      </div>
                      <div class="space-y-1">
                        ${(plan.pedestrian?.gates || []).map((g) => html`
                          <div key=${g.gate}><b>${g.time} · ${g.gate}</b> → ${isTe ? g.direction_te : g.direction_en} (${g.marshals} ${lbl('marshals', 'మార్షల్స్')})</div>
                        `)}
                      </div>
                    </div>

                    <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm text-xs">
                      <h3 class="font-bold text-sm mb-2">10. ${lbl('What Happens in the Next 30 Minutes (ASSUMED)', 'రాబోయే 30 నిమిషాల్లో ట్రాఫిక్')}</h3>
                      <div class="space-y-1.5">
                        ${(plan.prediction?.rows || []).slice(0, 5).map((r) => html`
                          <div key=${r.location} class="flex justify-between p-1.5 rounded bg-slate-50 dark:bg-slate-800/70">
                            <span class="font-medium">${r.location}</span>
                            <span>${isTe ? r.now_te : r.now_en} → <b>${isTe ? r.pred_te : r.pred_en}</b></span>
                          </div>
                        `)}
                      </div>
                    </div>
                  </div>

                  <!-- 11. Ready-to-Send Messages -->
                  <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm">
                    <h3 class="font-bold text-sm mb-2.5">11. ${lbl('Ready-to-Send Public & Department Messages', 'ప్రజలు & విభాగాలకు పంపే సందేశాలు')}</h3>
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      ${Object.entries(plan.briefs || {}).map(([k, b]) => html`
                        <div key=${k} class="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700 text-xs">
                          <div class="flex justify-between items-center mb-1.5">
                            <span class="font-bold">${b.title}</span>
                            <button onClick=${() => copyBrief(k, b.text)} class="px-2 py-0.5 rounded bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 font-semibold">
                              ${copiedKey === k ? '✅ Copied' : '📋 Copy'}
                            </button>
                          </div>
                          <p class="text-slate-600 dark:text-slate-300 leading-relaxed">${b.text}</p>
                        </div>
                      `)}
                    </div>
                  </div>

                  <!-- 12. Reliability & Transparency -->
                  <div class="bg-amber-500/10 border border-amber-500/30 rounded-2xl p-4 text-xs">
                    <h3 class="font-bold text-sm mb-1">12. ${lbl(`Plan Reliability Score: ${plan.confidence.overall_pct}% (${plan.confidence.passed}/6 checks passed · ASSUMED)`, `ప్రణాళిక విశ్వసనీయత: ${plan.confidence.overall_pct}%`)}</h3>
                    <p class="text-slate-700 dark:text-slate-300">
                      ${lbl(
                        'Road layout is real OpenStreetMap data. Crowd arrival patterns, vehicle share, signal timings, and officer counts are planning estimates (ASSUMED) until live police sensor counts are connected.',
                        'రోడ్డు మ్యాప్ వాస్తవ OpenStreetMap డేటా. వాహనాల సంఖ్య, సిగ్నల్ సమయాలు మరియు సిబ్బంది సంఖ్య ప్రణాళిక అంచనాలు (ASSUMED) మాత్రమే.'
                      )}
                    </p>
                  </div>
                `}
              </div>
            `}

            ${activeTab === 'ops' && html`
              <div class="space-y-4">
                <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4">
                  <h3 class="font-bold text-sm mb-2">${lbl('🛡️ 6 Internal Reliability Checks (ASSUMED)', '🛡️ 6 అంతర్గత విశ్వసనీయత తనిఖీలు')}</h3>
                  <div class="space-y-1.5 text-xs">
                    ${plan.confidence.checks.map((c) => html`
                      <div key=${c.id}>${c.passed ? '✅' : '❌'} <b>${isTe ? c.name_te : c.name_en}</b> — <code class="opacity-75">${c.detail}</code></div>
                    `)}
                  </div>
                </div>
                <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4">
                  <h3 class="font-bold text-sm mb-2">${lbl('🚦 Traffic Signal Recommendations [SIGNAL]', '🚦 ట్రాఫిక్ సిగ్నల్ సిఫార్సులు [SIGNAL]')}</h3>
                  <div class="space-y-2 text-xs">
                    ${(plan.signals || []).map((s) => html`
                      <div key=${s.tag} class="p-2 rounded-lg bg-slate-50 dark:bg-slate-800/70">
                        <b>${s.tag} ${s.name}</b> (V/C ${s.vc}, ${s.cycle_s}): ${isTe ? s.action_te : s.action_en} <i>(${s.activate})</i>
                      </div>
                    `)}
                  </div>
                </div>
              </div>
            `}

            ${activeTab === 'review' && plan.show_post_review && html`
              <div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 text-sm">
                <h3 class="font-bold mb-3">${lbl('📝 Post-Event Officer Review', '📝 ఈవెంట్ అనంతర సమీక్ష')}</h3>
                ${reviewSent ? html`<div class="text-emerald-600 font-semibold">✅ Review saved!</div>` : html`
                  <button onClick=${async () => {
                    await fetch('/api/post-event-review', {
                      method: 'POST', headers: { 'Content-Type': 'application/json' },
                      body: JSON.stringify({ session_id: plan.session_id }),
                    });
                    setReviewSent(true);
                  }} class="px-4 py-2 rounded-xl bg-blue-700 text-white font-semibold text-xs">${lbl('💾 Submit Quick Confirmation', '💾 సమీక్ష సేవ్ చేయండి')}</button>
                `}
              </div>
            `}
          </div>
        </div>
      `}
    </div>
  `;
}

ReactDOM.createRoot(document.getElementById('root')).render(html`<${App} />`);
