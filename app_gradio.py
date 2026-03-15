"""
F1 live standings + qualifying + bet on position in 5 laps.
Rooms: create or join with a code; everyone in the room sees who placed what bet.
Single Gradio app — run: python app_gradio.py
"""
import random
import string
import uuid
import gradio as gr
from openf1_client import (
    get_sessions,
    get_drivers,
    get_intervals,
    get_laps,
    get_race_control,
    qualifying_provisional_order,
    positions_from_intervals,
    positions_from_laps,
    max_lap_number,
)
from f1_ai import easy_ai_pick, smart_ai_pick

SESSION_KEY = "latest"

# Rooms: code -> { "bets": [...], "created_at": float }. Each bet has player_name, driver_number, position, etc.
ROOMS: dict[str, dict] = {}


def _room_code():
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=6))

# Test mode: when no race is on, use fake data. Lap increments each Refresh.
TEST_MODE = False
TEST_LAP = 10

# 2025 F1 grid + common recent numbers (so fallback always has a name). Updated from official F1 driver numbers.
TEST_DRIVERS = [
    {"driver_number": 1, "name_acronym": "VER", "full_name": "Max Verstappen"},
    {"driver_number": 4, "name_acronym": "NOR", "full_name": "Lando Norris"},
    {"driver_number": 5, "name_acronym": "BOR", "full_name": "Gabriel Bortoleto"},
    {"driver_number": 6, "name_acronym": "HAD", "full_name": "Isack Hadjar"},
    {"driver_number": 7, "name_acronym": "DOO", "full_name": "Jack Doohan"},
    {"driver_number": 10, "name_acronym": "GAS", "full_name": "Pierre Gasly"},
    {"driver_number": 12, "name_acronym": "ANT", "full_name": "Andrea Kimi Antonelli"},
    {"driver_number": 14, "name_acronym": "ALO", "full_name": "Fernando Alonso"},
    {"driver_number": 16, "name_acronym": "LEC", "full_name": "Charles Leclerc"},
    {"driver_number": 18, "name_acronym": "STR", "full_name": "Lance Stroll"},
    {"driver_number": 22, "name_acronym": "TSU", "full_name": "Yuki Tsunoda"},
    {"driver_number": 23, "name_acronym": "ALB", "full_name": "Alex Albon"},
    {"driver_number": 27, "name_acronym": "HUL", "full_name": "Nico Hülkenberg"},
    {"driver_number": 30, "name_acronym": "LAW", "full_name": "Liam Lawson"},
    {"driver_number": 31, "name_acronym": "OCO", "full_name": "Esteban Ocon"},
    {"driver_number": 43, "name_acronym": "COL", "full_name": "Franco Colapinto"},
    {"driver_number": 44, "name_acronym": "HAM", "full_name": "Lewis Hamilton"},
    {"driver_number": 55, "name_acronym": "SAI", "full_name": "Carlos Sainz"},
    {"driver_number": 63, "name_acronym": "RUS", "full_name": "George Russell"},
    {"driver_number": 81, "name_acronym": "PIA", "full_name": "Oscar Piastri"},
    {"driver_number": 87, "name_acronym": "BEA", "full_name": "Oliver Bearman"},
    # Past/recent numbers (2024 or reserve) so API data still resolves
    {"driver_number": 2, "name_acronym": "SAR", "full_name": "Logan Sargeant"},
    {"driver_number": 3, "name_acronym": "RIC", "full_name": "Daniel Ricciardo"},
    {"driver_number": 11, "name_acronym": "PER", "full_name": "Sergio Pérez"},
    {"driver_number": 20, "name_acronym": "MAG", "full_name": "Kevin Magnussen"},
    {"driver_number": 24, "name_acronym": "ZHO", "full_name": "Zhou Guanyu"},
    {"driver_number": 77, "name_acronym": "BOT", "full_name": "Valtteri Bottas"},
]
# Standings order P1–P20 for test (2025 grid order)
TEST_POSITIONS = [
    (1, None), (4, 2.1), (81, 5.4), (16, 8.2), (44, 12.8), (63, 18.5), (14, 22.3),
    (18, 28.1), (22, 35.0), (30, 42.2), (23, 48.1), (55, 55.0), (27, 61.2), (5, 68.0),
    (31, 75.1), (87, 82.0), (10, 89.0), (43, 96.5), (12, 104.2), (6, 112.0),
]
# Qualifying: (driver_number, best lap sec) for test
TEST_QUALIFYING_TIMES = [
    (1, 82.104), (4, 82.312), (81, 82.456), (16, 82.567), (44, 82.701), (63, 82.889),
    (14, 83.012), (18, 83.234), (22, 83.456), (30, 83.678), (23, 83.890), (55, 84.012),
    (27, 84.234), (5, 84.456), (31, 84.678), (87, 84.890), (10, 85.012), (43, 85.234),
    (12, 85.456), (6, 85.678),
]
TEST_RACE_CONTROL = [
    {"message": "GREEN LIGHT - PIT EXIT OPEN"},
    {"message": "CAR 44 (HAM) TIME 1:23.456 DELETED - TRACK LIMITS AT TURN 9"},
    {"message": "DOUBLE YELLOW IN TRACK SECTOR 2"},
    {"message": "RED FLAG - Session suspended"},
    {"message": "TRACK CLEAR - Session resuming at 14:05"},
    {"message": "CHEQUERED FLAG"},
]

# Fallback when API returns no driver list (e.g. 404): driver_number -> abbreviation
FALLBACK_DRIVER_NAMES = {d["driver_number"]: d.get("name_acronym") or str(d["driver_number"]) for d in TEST_DRIVERS}

# Replay mode: past race from OpenF1, step through lap-by-lap
REPLAY_MODE = False
REPLAY_SESSION_KEY = None
REPLAY_SESSION_INFO = None
REPLAY_LAP = 1
REPLAY_MAX_LAP = 1
REPLAY_LAPS_CACHE = []
REPLAY_DRIVERS_CACHE = []


def _driver_name(driver_number, driver_by_num=None):
    """Resolve driver number to display name (VER, NOR, etc.), using API data or fallback."""
    val = (driver_by_num or {}).get(driver_number) if driver_by_num else None
    if isinstance(val, dict):
        name = val.get("name_acronym") or val.get("full_name")
    elif isinstance(val, str):
        name = val
    else:
        name = None
    return name or FALLBACK_DRIVER_NAMES.get(driver_number) or f"#{driver_number}"


def _session():
    global REPLAY_MODE, REPLAY_SESSION_INFO
    if REPLAY_MODE and REPLAY_SESSION_INFO:
        return REPLAY_SESSION_INFO
    sk = SESSION_KEY if SESSION_KEY else "latest"
    s = get_sessions(session_key=sk)
    return s[0] if s else None


def _drivers():
    global REPLAY_MODE, REPLAY_DRIVERS_CACHE
    if REPLAY_MODE and REPLAY_DRIVERS_CACHE:
        return REPLAY_DRIVERS_CACHE
    return get_drivers(SESSION_KEY) or []


def _positions():
    """Live: try intervals first (race only); if empty, fall back to lap-based order for 'latest'."""
    global REPLAY_MODE, REPLAY_LAPS_CACHE, REPLAY_LAP
    if REPLAY_MODE and REPLAY_LAPS_CACHE:
        return positions_from_laps(REPLAY_LAPS_CACHE, REPLAY_LAP)
    intervals = get_intervals(SESSION_KEY)
    pos_list = positions_from_intervals(intervals)
    if pos_list:
        return pos_list
    # No intervals (e.g. qualifying, or intervals 404). For "latest", try laps so we show something.
    if SESSION_KEY == "latest":
        laps = get_laps(SESSION_KEY)
        lap_num = max_lap_number(laps)
        if laps and lap_num >= 1:
            return positions_from_laps(laps, lap_num)
    return []


def _current_lap():
    global TEST_MODE, TEST_LAP, REPLAY_MODE, REPLAY_LAP
    if REPLAY_MODE:
        return REPLAY_LAP
    if TEST_MODE:
        return TEST_LAP
    return max_lap_number(get_laps(SESSION_KEY))


def _qualifying_order():
    global REPLAY_MODE, REPLAY_SESSION_KEY
    if REPLAY_MODE and REPLAY_SESSION_KEY:
        return qualifying_provisional_order(REPLAY_SESSION_KEY)
    return qualifying_provisional_order(SESSION_KEY)


def _race_control_recent(n=10):
    global REPLAY_MODE, REPLAY_SESSION_KEY
    sk = REPLAY_SESSION_KEY if (REPLAY_MODE and REPLAY_SESSION_KEY) else SESSION_KEY
    msgs = get_race_control(sk) or []
    return msgs[-n:] if msgs else []


def _resolve_bets(positions_list, lap=None, bets_list=None):
    if lap is None:
        lap = _current_lap()
    by_driver = {p["driver_number"]: p["position"] for p in positions_list}
    bets = bets_list if bets_list is not None else []
    for b in bets:
        if b.get("resolved"):
            continue
        if lap < b.get("resolves_at_lap", 0):
            continue
        b["resolved"] = True
        b["resolved_at_lap"] = lap
        b["actual_position"] = by_driver.get(b["driver_number"])
        b["won"] = b["actual_position"] == b["position"]


def _build_test_data():
    """Build session/standings/qualifying/race control from TEST_* and resolve bets. Increments TEST_LAP."""
    global TEST_MODE, TEST_LAP
    TEST_MODE = True
    driver_by_num = {d["driver_number"]: d for d in TEST_DRIVERS}
    pos_list = [
        {"position": i, "driver_number": dn, "gap_to_leader": gap}
        for i, (dn, gap) in enumerate(TEST_POSITIONS, start=1)
    ]
    lap = TEST_LAP
    session_md = f"**Session:** Test session (no live race)  \n**Lap:** {lap}  \n*(Lap +1 on each Refresh)*"

    rows = []
    for p in pos_list:
        d = driver_by_num.get(p["driver_number"], {})
        name = d.get("name_acronym", p["driver_number"])
        gap_s = "—" if p["gap_to_leader"] is None else f"+{p['gap_to_leader']:.2f}s"
        rows.append([p["position"], p["driver_number"], name, gap_s])
    standings_df = rows

    driver_choices = [(f"{driver_by_num.get(p['driver_number'], {}).get('name_acronym', p['driver_number'])} (P{p['position']})", p["driver_number"]) for p in pos_list]

    qualifying_md = "### Provisional pole (test): **VER** (82.104s)\n\n| P | # | Driver | Time |\n|----|----|--------|------|\n"
    for i, (dn, t) in enumerate(TEST_QUALIFYING_TIMES[:15], start=1):
        nm = driver_by_num.get(dn, {}).get("name_acronym", dn)
        qualifying_md += f"| {i} | {dn} | {nm} | {t:.3f} |\n"

    race_md = "### Recent messages (test)\n" + "\n".join(f"- {m['message']}" for m in TEST_RACE_CONTROL)

    for room_data in ROOMS.values():
        _resolve_bets(pos_list, lap=lap, bets_list=room_data.get("bets"))
    TEST_LAP += 1
    return session_md, standings_df, qualifying_md, race_md, driver_choices


def fetch_and_build(use_test_data=False):
    global TEST_MODE
    err = None
    session_md = "—"
    standings_df = None
    qualifying_md = ""
    race_md = ""
    driver_choices = []

    if use_test_data:
        session_md, standings_df, qualifying_md, race_md, driver_choices = _build_test_data()
        return session_md, standings_df, qualifying_md, race_md, driver_choices, None

    TEST_MODE = False
    try:
        s = _session()
        drivers = _drivers()
        pos_list = _positions()
        lap = _current_lap()
        session_label = (s or {}).get("session_name") or (s or {}).get("session_type") or "—"
        if REPLAY_MODE:
            session_label = f"Replay — {session_label}"
        session_md = f"**Session:** {session_label}  \n**Lap:** {lap}"
        if not pos_list and SESSION_KEY == "latest":
            session_md += "\n\n*No live standings yet — the intervals feed is only available during a race. Try a past session from the dropdown, or refresh when the race is on.*"

        # Standings table
        driver_by_num = {d["driver_number"]: d for d in drivers}
        rows = []
        for p in pos_list:
            name = _driver_name(p["driver_number"], driver_by_num)
            gap = p.get("gap_to_leader")
            gap_s = "—" if gap is None else (f"+{gap:.2f}s" if isinstance(gap, (int, float)) else str(gap))
            rows.append([p["position"], p["driver_number"], name, gap_s])
        standings_df = rows if rows else [["—", "—", "No data", "—"]]

        # Driver dropdown choices
        driver_choices = [(f"{_driver_name(p['driver_number'], driver_by_num)} (P{p['position']})", p["driver_number"]) for p in pos_list]
        if not driver_choices and drivers:
            driver_choices = [(_driver_name(d["driver_number"], driver_by_num), d["driver_number"]) for d in drivers]

        # Qualifying (if session is qualifying or we have lap times)
        stype = (s or {}).get("session_type") or ""
        if "Qualifying" in stype or "qualifying" in stype.lower():
            q_order = _qualifying_order()
            if q_order:
                pole = q_order[0]
                pole_name = _driver_name(pole["driver_number"], driver_by_num)
                qualifying_md = f"### Provisional pole: **{pole_name}** ({pole['lap_duration']:.3f}s)\n\n"
                qualifying_md += "| P | # | Driver | Time |\n|----|----|--------|------|\n"
                for r in q_order[:15]:
                    nm = _driver_name(r["driver_number"], driver_by_num)
                    qualifying_md += f"| {r['position']} | {r['driver_number']} | {nm} | {r['lap_duration']:.3f} |\n"

        # Race control (recent)
        recent = _race_control_recent(8)
        if recent:
            race_md = "### Recent messages\n"
            for m in reversed(recent):
                msg = (m.get("message") or "").strip()
                if msg:
                    race_md += f"- {msg[:100]}{'…' if len(msg) > 100 else ''}\n"

        for room_data in ROOMS.values():
            _resolve_bets(pos_list, bets_list=room_data.get("bets"))
    except Exception as e:
        err = str(e)
        session_md = f"Error: {err}"
        if not driver_choices:
            driver_choices = [("— No session —", 0)]

    return session_md, standings_df, qualifying_md or "—", race_md or "—", driver_choices, err


def create_room(player_name, state_room, state_name):
    name = (player_name or "").strip() or "Host"
    code = _room_code()
    ROOMS[code] = {"bets": [], "created_at": __import__("time").time()}
    status = f"Room **{code}** created. Share this code with friends. You're in as **{name}**."
    return code, name, status


def join_room(room_code, player_name, state_room, state_name):
    code = (room_code or "").strip().upper()[:6]
    name = (player_name or "").strip() or "Player"
    if not code:
        return state_room, state_name, "Enter a room code."
    if code not in ROOMS:
        return state_room, state_name, f"No room with code **{code}**. Check the code or create a new room."
    status = f"Joined room **{code}** as **{name}**."
    return code, name, status


def place_bet(driver_number, position, room_code, player_name):
    if driver_number is None or position is None:
        return "Select driver and position.", None
    if not room_code or room_code not in ROOMS:
        return "Create or join a room first, then place a bet.", None
    name = (player_name or "").strip() or "Anonymous"
    try:
        lap = _current_lap()
    except Exception:
        lap = 0
    bet = {
        "id": str(uuid.uuid4())[:8],
        "player_name": name,
        "driver_number": int(driver_number),
        "position": int(position),
        "placed_at_lap": lap,
        "resolves_at_lap": lap + 5,
        "resolved": False,
        "won": None,
    }
    ROOMS[room_code]["bets"].append(bet)
    dr_name = _driver_name(int(driver_number))
    return f"**{name}** bet {dr_name} → P{position} in 5 laps (resolves lap {lap + 5}).", None


def format_bets(room_code):
    if not room_code or room_code not in ROOMS:
        return "Create or join a room to see bets."
    bets_list = ROOMS[room_code].get("bets", [])
    if not bets_list:
        return "No bets in this room yet."
    lines = []
    if TEST_MODE:
        driver_by_num = {d["driver_number"]: d for d in TEST_DRIVERS}
    else:
        driver_by_num = {d["driver_number"]: d for d in (_drivers() or [])}
    for b in bets_list:
        driver_name = _driver_name(b["driver_number"], driver_by_num)
        who = b.get("player_name", "?")
        if b.get("resolved"):
            res = "Won" if b.get("won") else "Lost"
            lines.append(f"- **{who}**: {driver_name} → P{b['position']} (actual P{b.get('actual_position', '?')}) — {res}")
        else:
            lines.append(f"- **{who}**: {driver_name} → P{b['position']} in 5 laps (from lap {b['placed_at_lap']}, resolves lap {b['resolves_at_lap']})")
    return "\n".join(lines)


def player_stats(room_code, player_name):
    """Return a short win‑rate summary string for the current player in this room."""
    if not room_code or room_code not in ROOMS:
        return "Win rate: —"
    name = (player_name or "").strip()
    if not name:
        return "Win rate: —"
    bets_list = ROOMS[room_code].get("bets", [])
    my_bets = [b for b in bets_list if b.get("player_name") == name]
    if not my_bets:
        return f"Win rate for **{name}**: no bets yet."
    resolved = [b for b in my_bets if b.get("resolved")]
    if not resolved:
        return f"Win rate for **{name}**: 0 wins (0 resolved bets)."
    wins = [b for b in resolved if b.get("won")]
    win_rate = (len(wins) / len(resolved)) * 100.0
    return f"Win rate for **{name}**: {len(wins)}/{len(resolved)} wins ({win_rate:.1f}%)."


def celebration_banner(room_code, player_name):
    """Return celebratory HTML when the player just won a bet on this lap, else empty."""
    if not room_code or room_code not in ROOMS:
        return ""
    name = (player_name or "").strip()
    if not name:
        return ""
    try:
        lap = _current_lap()
    except Exception:
        return ""
    bets_list = ROOMS[room_code].get("bets", [])
    just_won = any(
        b.get("player_name") == name
        and b.get("won")
        and b.get("resolved")
        and b.get("resolved_at_lap") == lap
        for b in bets_list
    )
    if not just_won:
        return ""
    # Simple "confetti" banner using CSS — light but fun.
    return """
<div style="
  position: relative;
  padding: 12px 16px;
  margin-top: 8px;
  border-radius: 8px;
  background: linear-gradient(90deg, #b30000, #ff1744);
  color: white;
  font-weight: 700;
  text-align: center;
  box-shadow: 0 0 12px rgba(0,0,0,0.4);
">
  🎉 Bet WON! 🎉
</div>
"""


def load_sessions_for_year(year):
    """Load sessions for a year; return (choices for dropdown, error). Choices: (label, session_key)."""
    if not year:
        return [], "Select a year."
    try:
        y = int(year)
        sessions = get_sessions(year=y)
    except Exception as e:
        return [], str(e)
    if not sessions:
        return [], "No sessions found for this year."
    choices = []
    for s in sessions:
        stype = (s.get("session_type") or "")
        if stype not in ("Race", "Sprint", "Qualifying"):
            continue
        circuit = s.get("circuit_short_name") or s.get("circuit_key") or "?"
        date_start = s.get("date_start") or ""
        if date_start and len(date_start) >= 10:
            date_start = date_start[:10]
        label = f"{circuit} — {stype} ({date_start})"
        choices.append((label, str(s.get("session_key", ""))))
    if not choices:
        return [], "No Race/Sprint/Qualifying sessions found."
    return choices, None


def load_available_races(year):
    """Load session choices for the main Session dropdown.
    When not replaying, include 'Live (latest)'; in replay mode, only show concrete sessions.
    """
    global REPLAY_MODE
    choices = []
    if not REPLAY_MODE:
        choices.append(("Live (latest)", "latest"))
    session_choices, err = load_sessions_for_year(year)
    if session_choices:
        choices.extend(session_choices)
    return choices


def on_session_select(session_key, use_test_data, room_code, player_name):
    """Set global SESSION_KEY and refresh the view so the selected session loads."""
    global SESSION_KEY
    SESSION_KEY = (session_key or "latest") if session_key else "latest"
    return refresh_ui(use_test_data, room_code, None, player_name)


def load_race_replay(session_key):
    """Load a past session for replay. Sets REPLAY_* globals. Returns (max_lap, session_label, error)."""
    global REPLAY_MODE, REPLAY_SESSION_KEY, REPLAY_SESSION_INFO, REPLAY_LAP, REPLAY_MAX_LAP
    global REPLAY_LAPS_CACHE, REPLAY_DRIVERS_CACHE
    if not session_key:
        return 1, "", "Select a session."
    try:
        sk = str(session_key)
        sessions = get_sessions(session_key=sk)
        if not sessions:
            return 1, "", "Session not found."
        REPLAY_SESSION_INFO = sessions[0]
        laps = get_laps(session_key=sk)
        drivers = get_drivers(session_key=sk) or []
        max_lap = max_lap_number(laps) if laps else 1
        REPLAY_MODE = True
        REPLAY_SESSION_KEY = sk
        REPLAY_LAPS_CACHE = laps
        REPLAY_DRIVERS_CACHE = drivers
        REPLAY_LAP = 1
        REPLAY_MAX_LAP = max(1, max_lap)
        name = REPLAY_SESSION_INFO.get("session_name") or REPLAY_SESSION_INFO.get("session_type") or "Replay"
        circuit = REPLAY_SESSION_INFO.get("circuit_short_name") or ""
        return REPLAY_MAX_LAP, f"{circuit} — {name}", None
    except Exception as e:
        return 1, "", str(e)


def refresh_ui(use_test_data=False, room_code=None, replay_lap=None, player_name=None):
    global REPLAY_LAP
    if replay_lap is not None and not use_test_data:
        try:
            REPLAY_LAP = max(1, int(replay_lap))
        except (TypeError, ValueError):
            pass
    session_md, standings_df, qualifying_md, race_md, driver_choices, err = fetch_and_build(use_test_data)
    bets_txt = format_bets(room_code)
    stats_txt = player_stats(room_code, player_name)
    celebration_html = celebration_banner(room_code, player_name)
    dd_value = driver_choices[0][1] if driver_choices else None
    return (
        session_md,
        standings_df,
        qualifying_md,
        race_md,
        gr.update(choices=driver_choices, value=dd_value),
        bets_txt,
        stats_txt,
        celebration_html,
    )


def on_place_bet(driver_number, position, room_code, player_name):
    msg, _ = place_bet(driver_number, position, room_code, player_name)
    stats_txt = player_stats(room_code, player_name)
    return msg, format_bets(room_code), stats_txt, ""


def place_ai_bet(room_code, ai_level: str):
    """Place one bet for the selected AI (Easy or Smart). Returns (message, bets_md)."""
    if not room_code or room_code not in ROOMS:
        return "Create or join a room first.", format_bets(room_code)
    if ai_level not in ("Easy", "Smart"):
        return "Select an AI opponent (Easy or Smart).", format_bets(room_code)
    try:
        pos_list = _positions()
        if not pos_list:
            return "No standings data yet. Click **Refresh** to load session, then try again.", format_bets(room_code)
        if ai_level == "Easy":
            pick = easy_ai_pick(pos_list)
        else:
            qualy = _qualifying_order()
            drivers = _drivers()
            pick = smart_ai_pick(pos_list, qualy or [], drivers)
        if not pick:
            return "AI could not pick a bet (no data).", format_bets(room_code)
        driver_number, position = pick
        lap = _current_lap()
        bet = {
            "id": str(uuid.uuid4())[:8],
            "player_name": f"AI ({ai_level})",
            "driver_number": int(driver_number),
            "position": int(position),
            "placed_at_lap": lap,
            "resolves_at_lap": lap + 5,
            "resolved": False,
            "won": None,
        }
        ROOMS[room_code]["bets"].append(bet)
        dr_name = _driver_name(int(driver_number))
        return f"**AI ({ai_level})** bet {dr_name} → P{position} in 5 laps (resolves lap {lap + 5}).", format_bets(room_code)
    except Exception as e:
        return f"AI bet failed: {e}", format_bets(room_code)


def on_create_room(player_name, state_room, state_name):
    code, name, status = create_room(player_name, state_room, state_name)
    return code, name, status, format_bets(code), player_stats(code, name), ""


def on_join_room(room_code, player_name, state_room, state_name):
    out = join_room(room_code, player_name, state_room, state_name)
    if len(out) == 3 and out[0] in ROOMS:  # success: code, name, status
        code, name, status = out
        return code, name, status, format_bets(code), player_stats(code, name), ""
    # failure: state_room, state_name, status
    s_room, s_name, status = out
    return s_room, s_name, status, format_bets(s_room), "Win rate: —", ""


def on_load_sessions(year):
    """Populate the single Session dropdown with Live + races for the selected year."""
    choices = load_available_races(year)
    return gr.update(choices=choices, value=choices[0][1] if choices else "latest")


def on_load_race(session_key, room_code, player_name):
    max_lap, label, err = load_race_replay(session_key)
    if err:
        # Keep slider hidden but still refresh UI so user sees error state.
        slider_update = gr.update(visible=False)
        session_md, standings_df, qualifying_md, race_md, driver_dd_update, bets_txt, stats_txt, cele_html = refresh_ui(
            False, room_code, None, player_name
        )
        return (
            slider_update,
            session_md,
            standings_df,
            qualifying_md,
            race_md,
            driver_dd_update,
            bets_txt,
            stats_txt,
            cele_html,
        )
    # Set up replay slider, then refresh UI from lap 1 for this session.
    slider_update = gr.update(minimum=1, maximum=max_lap, value=1, visible=True)
    session_md, standings_df, qualifying_md, race_md, driver_dd_update, bets_txt, stats_txt, cele_html = refresh_ui(
        False, room_code, 1, player_name
    )
    return (
        slider_update,
        session_md,
        standings_df,
        qualifying_md,
        race_md,
        driver_dd_update,
        bets_txt,
        stats_txt,
        cele_html,
    )


with gr.Blocks(
    title="F1 — Race Room",
) as demo:
    gr.Markdown("## F1 Race Room")
    gr.Markdown("Live timing, 5‑lap bets, and replay — powered by OpenF1.")

    with gr.Accordion("Room (create or join)", open=True):
        room_name_in = gr.Textbox(label="Your name", placeholder="e.g. Alice", value="")
        room_code_in = gr.Textbox(label="Room code (to join)", placeholder="e.g. ABC123", value="")
        with gr.Row():
            create_btn = gr.Button("Create room")
            join_btn = gr.Button("Join room")
        room_status = gr.Markdown(value="No room yet — create a room or join with a code.")
    state_room_code = gr.State(value=None)
    state_player_name = gr.State(value=None)

    test_cb = gr.Checkbox(
        label="Use test data",
        value=False,
        info="Use a fake race when no live session is available.",
    )

    with gr.Accordion("Session & replay", open=True):
        gr.Markdown("**Session:** pick a year and race, then use **Refresh** or **Replay**.")
        session_year_dd = gr.Dropdown(label="Year", choices=["2026", "2025", "2024", "2023", "2022"], value="2026")
        load_sessions_btn = gr.Button("Load sessions")
        session_dd = gr.Dropdown(
            label="Session",
            choices=[("Live (latest)", "latest")],
            value="latest",
            info="View: select then Refresh. Replay: select then click Replay lap-by-lap.",
        )
        with gr.Row():
            load_race_btn = gr.Button("Replay lap-by-lap", variant="secondary")
        replay_lap_slider = gr.Slider(
            minimum=1, maximum=57, value=1, step=1,
            label="Replay lap (standings at this lap)",
            visible=False,
        )

    session_md = gr.Markdown(value="Click **Refresh** to load session.")
    standings_df = gr.Dataframe(
        headers=["P", "#", "Driver", "Gap"],
        value=[["—", "—", "—", "—"]],
        interactive=False,
    )
    qualifying_md = gr.Markdown(value="—")
    race_md = gr.Markdown(value="—")

    with gr.Row():
        ref_btn = gr.Button("Refresh", variant="primary")
        driver_dd = gr.Dropdown(label="Driver", choices=[], allow_custom_value=False)
        position_dd = gr.Dropdown(label="Position (1–20)", choices=[str(i) for i in range(1, 21)], value="1")
        bet_btn = gr.Button("Place bet")

    gr.Markdown("**Play against AI:** choose opponent and click *AI places bet* to have the AI bet in your room.")
    with gr.Row():
        ai_opponent_dd = gr.Dropdown(
            label="AI opponent",
            choices=["None", "Easy", "Smart"],
            value="None",
            info="Easy: position + random. Smart: qualy, car strength, pole-to-win.",
        )
        ai_bet_btn = gr.Button("AI places bet")

    bet_msg = gr.Markdown(value="")
    bets_display = gr.Markdown(value="Create or join a room to see bets.")
    stats_md = gr.Markdown(value="Win rate: —")
    celebration_html = gr.HTML(value="")

    create_btn.click(
        on_create_room,
        inputs=[room_name_in, state_room_code, state_player_name],
        outputs=[state_room_code, state_player_name, room_status, bets_display, stats_md, celebration_html],
    )
    join_btn.click(
        on_join_room,
        inputs=[room_code_in, room_name_in, state_room_code, state_player_name],
        outputs=[state_room_code, state_player_name, room_status, bets_display, stats_md, celebration_html],
    )

    ref_btn.click(
        refresh_ui,
        inputs=[test_cb, state_room_code, replay_lap_slider, state_player_name],
        outputs=[
            session_md,
            standings_df,
            qualifying_md,
            race_md,
            driver_dd,
            bets_display,
            stats_md,
            celebration_html,
        ],
    )

    def on_load_sessions(year):
        choices = load_available_races(year)
        return gr.update(choices=choices, value=choices[0][1] if choices else "latest")

    load_sessions_btn.click(
        on_load_sessions,
        inputs=[session_year_dd],
        outputs=[session_dd],
    )

    session_dd.change(
        on_session_select,
        inputs=[session_dd, test_cb, state_room_code, state_player_name],
        outputs=[
            session_md,
            standings_df,
            qualifying_md,
            race_md,
            driver_dd,
            bets_display,
            stats_md,
            celebration_html,
        ],
    )

    load_race_btn.click(
        on_load_race,
        inputs=[session_dd, state_room_code, state_player_name],
        outputs=[
            replay_lap_slider,
            session_md,
            standings_df,
            qualifying_md,
            race_md,
            driver_dd,
            bets_display,
            stats_md,
            celebration_html,
        ],
    )
    replay_lap_slider.change(
        refresh_ui,
        inputs=[test_cb, state_room_code, replay_lap_slider, state_player_name],
        outputs=[
            session_md,
            standings_df,
            qualifying_md,
            race_md,
            driver_dd,
            bets_display,
            stats_md,
            celebration_html,
        ],
    )

    bet_btn.click(
        on_place_bet,
        inputs=[driver_dd, position_dd, state_room_code, state_player_name],
        outputs=[bet_msg, bets_display, stats_md, celebration_html],
    )

    def on_ai_bet(room_code, ai_level, player_name):
        if ai_level == "None":
            return (
                "Select **Easy** or **Smart** to add an AI opponent.",
                format_bets(room_code),
                player_stats(room_code, player_name),
                celebration_banner(room_code, player_name),
            )
        msg, bets_md = place_ai_bet(room_code, ai_level)
        stats_txt = player_stats(room_code, player_name)
        cele_html = celebration_banner(room_code, player_name)
        return msg, bets_md, stats_txt, cele_html

    ai_bet_btn.click(
        on_ai_bet,
        inputs=[state_room_code, ai_opponent_dd, state_player_name],
        outputs=[bet_msg, bets_display, stats_md, celebration_html],
    )

    def on_page_load(use_test_data, room_code):
        choices = load_available_races("2026")
        session_md_out, standings_df, qualifying_md, race_md, driver_choices, err = fetch_and_build(use_test_data)
        bets_txt = format_bets(room_code)
        dd_value = driver_choices[0][1] if driver_choices else None
        return (
            gr.update(choices=choices, value="latest"),
            session_md_out,
            standings_df,
            qualifying_md,
            race_md,
            gr.update(choices=driver_choices, value=dd_value),
            bets_txt,
            "Win rate: —",
            "",
        )

    demo.load(
        on_page_load,
        inputs=[test_cb, state_room_code],
        outputs=[session_dd, session_md, standings_df, qualifying_md, race_md, driver_dd, bets_display, stats_md, celebration_html],
    )

def launch_app():
    """Single entrypoint for local and deployed runs (uses PORT and GRADIO_SHARE env)."""
    import os
    port = int(os.environ.get("PORT", 7860))
    share = os.environ.get("GRADIO_SHARE", "false").lower() in ("1", "true", "yes")
    demo.launch(
        server_name="0.0.0.0",
        server_port=port,
        share=share,
        theme=gr.themes.Soft(primary_hue="red", neutral_hue="gray", font=("system-ui", "sans-serif")),
    )


if __name__ == "__main__":
    launch_app()
