"""
OpenF1 API client. Fetches live/historical session, drivers, intervals (positions), and laps.
Rate limit: 3 req/s, 30 req/min (free tier). Use session_key=latest for current session.
Intervals and some endpoints return 404 when no race is live (e.g. Qualifying only); we return [] instead of raising.
"""
import requests

BASE = "https://api.openf1.org/v1"


def _get(path: str, params: dict | None = None, default=None):
    """Fetch JSON; on 404/5xx/timeout return default (default [] for list endpoints)."""
    try:
        r = requests.get(f"{BASE}{path}", params=params or {}, timeout=10)
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, list) else data
    except requests.RequestException:
        return [] if default is None else default


def get_sessions(year: int | None = None, session_key: str | None = None) -> list:
    """Get session(s). Use session_key='latest' for current, or year=2025 for list of sessions that year."""
    params = {}
    if year is not None:
        params["year"] = year
    if session_key is not None:
        params["session_key"] = session_key
    elif year is None:
        params["session_key"] = "latest"
    return _get("/sessions", params, default=[]) or []


def get_drivers(session_key: str = "latest") -> list:
    """Drivers in session (driver_number, name_acronym, full_name, team_name, etc.)."""
    return _get("/drivers", {"session_key": session_key}, default=[]) or []


def get_intervals(session_key: str = "latest") -> list:
    """Real-time intervals (race only). 404 when latest session is not a race — we return []."""
    return _get("/intervals", {"session_key": session_key}, default=[]) or []


def get_laps(session_key: str = "latest", driver_number: int | None = None, lap_number: int | None = None) -> list:
    """Lap times. Optional filters: driver_number, lap_number. Returns [] on 404."""
    params = {"session_key": session_key}
    if driver_number is not None:
        params["driver_number"] = driver_number
    if lap_number is not None:
        params["lap_number"] = lap_number
    return _get("/laps", params, default=[]) or []


def positions_from_intervals(intervals: list) -> list[dict]:
    """
    Build current race order from intervals. Each row has driver_number, position (1-based), gap_to_leader.
    Leader has gap_to_leader null. Sort by gap_to_leader (null first, then numeric).
    """
    if not intervals:
        return []
    # Use latest timestamp per driver (intervals stream updates over time)
    by_driver = {}
    for row in intervals:
        dn = row.get("driver_number")
        if dn is None:
            continue
        by_driver[dn] = row
    # Sort: leader (gap_to_leader is None) first, then by gap
    def sort_key(item):
        g = item.get("gap_to_leader")
        if g is None:
            return (-1, 0)
        if isinstance(g, str) and "LAP" in g.upper():
            return (1, 999)
        try:
            return (0, float(g))
        except (TypeError, ValueError):
            return (0, 999)
    ordered = sorted(by_driver.values(), key=sort_key)
    out = []
    for i, row in enumerate(ordered, start=1):
        out.append({
            "position": i,
            "driver_number": row.get("driver_number"),
            "gap_to_leader": row.get("gap_to_leader"),
            "interval": row.get("interval"),
            "date": row.get("date"),
        })
    return out


def max_lap_number(laps: list) -> int:
    """Current race lap (max lap_number across all drivers)."""
    if not laps:
        return 0
    return max((l.get("lap_number") or 0) for l in laps)


def get_race_control(session_key: str = "latest") -> list:
    """Race control messages: flags, session status, incidents, deleted times, etc. Returns [] on 404."""
    return _get("/race_control", {"session_key": session_key}, default=[]) or []


def positions_from_laps(laps: list, at_lap: int) -> list[dict]:
    """
    Replay: compute race order at a given lap from lap times.
    For each driver, total_time = sum(lap_duration for lap_number 1..at_lap). Sort by total_time.
    Returns list of { position, driver_number, gap_to_leader }.
    """
    if not laps or at_lap < 1:
        return []
    totals: dict[int, float] = {}
    for row in laps:
        ln = row.get("lap_number")
        dn = row.get("driver_number")
        dur = row.get("lap_duration") or row.get("duration")
        if ln is None or dn is None or dur is None or ln > at_lap:
            continue
        try:
            totals[dn] = totals.get(dn, 0.0) + float(dur)
        except (TypeError, ValueError):
            continue
    if not totals:
        return []
    ordered = sorted(totals.items(), key=lambda x: x[1])
    leader_time = ordered[0][1]
    out = []
    for i, (dn, t) in enumerate(ordered, start=1):
        gap = None if i == 1 else round(t - leader_time, 3)
        out.append({"position": i, "driver_number": dn, "gap_to_leader": gap})
    return out


def qualifying_provisional_order(session_key: str = "latest") -> list[dict]:
    """
    For qualifying sessions: each driver's best lap time → provisional order.
    Returns list of { position, driver_number, lap_duration, lap_number } sorted by lap_duration (P1 = pole).
    get_laps returns [] on 404, so this returns [] when no lap data.
    """
    laps = get_laps(session_key=session_key)
    if not laps:
        return []
    best_per_driver: dict[int, dict] = {}
    for row in laps:
        dn = row.get("driver_number")
        duration = row.get("lap_duration")
        if dn is None or duration is None:
            continue
        try:
            d = float(duration)
        except (TypeError, ValueError):
            continue
        if dn not in best_per_driver or d < best_per_driver[dn]["lap_duration"]:
            best_per_driver[dn] = {
                "driver_number": dn,
                "lap_duration": d,
                "lap_number": row.get("lap_number"),
            }
    ordered = sorted(best_per_driver.values(), key=lambda x: x["lap_duration"])
    return [
        {"position": i, "driver_number": o["driver_number"], "lap_duration": o["lap_duration"], "lap_number": o.get("lap_number")}
        for i, o in enumerate(ordered, start=1)
    ]
