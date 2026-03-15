"""
AI opponents for F1 position betting (next 5 laps).
- Easy: position-informed + random (uses current standings only).
- Smart: qualifying position, car/team strength, pole-to-win tendency.
"""
import random
from typing import Optional

# Pole-to-win conversion tendency by driver (approximate, for P1 bets). 0 = low, 1 = high.
# Based on recent seasons; driver_number -> float in [0, 1].
POLE_TO_WIN_TENDENCY = {
    1: 0.85,   # VER
    4: 0.35,   # NOR
    81: 0.30,  # PIA
    16: 0.45,  # LEC
    44: 0.70,  # HAM
    63: 0.25,  # RUS
    14: 0.55,  # ALO
    55: 0.40,  # SAI
    11: 0.20,  # PER
    22: 0.15,  # TSU
    23: 0.10,  # ALB
    27: 0.15,  # HUL
    31: 0.10,  # OCO
    10: 0.15,  # GAS
    18: 0.10,  # STR
    2: 0.05,   # SAR
    3: 0.15,   # RIC
    20: 0.08,  # MAG
    24: 0.08,  # ZHO
    77: 0.25,  # BOT
    12: 0.20,  # ANT
    5: 0.05,   # BOR
    6: 0.05,   # HAD
    7: 0.05,   # DOO
    30: 0.10,  # LAW
    43: 0.05,  # COL
    87: 0.15,  # BEA
}

# Car/team strength for the season (approximate 2024/2025). team_name (lower) -> modifier.
# Modifier multiplies "hold position" likelihood. >1 = stronger car.
TEAM_STRENGTH = {
    "red_bull": 1.35,
    "red bull": 1.35,
    "ferrari": 1.20,
    "mclaren": 1.18,
    "mercedes": 1.12,
    "aston_martin": 1.05,
    "alpine": 0.95,
    "williams": 0.92,
    "rb": 0.90,
    "kick sauber": 0.88,
    "sauber": 0.88,
    "haas": 0.85,
    "racing bulls": 0.90,
}

# Default strength when team not in map
DEFAULT_TEAM_STRENGTH = 0.95


def _team_strength(driver: dict) -> float:
    team = (driver.get("team_name") or driver.get("team_key") or "")
    key = team.lower().strip().replace("-", " ")
    return TEAM_STRENGTH.get(key, DEFAULT_TEAM_STRENGTH)


def _pole_to_win(driver_number: int) -> float:
    return POLE_TO_WIN_TENDENCY.get(driver_number, 0.12)


def easy_ai_pick(positions_list: list[dict]) -> Optional[tuple[int, int]]:
    """
    Position-informed + random. Picks one (driver_number, target_position).
    Prefers drivers in top 10; target = current position + small random delta, clamped 1–20.
    """
    if not positions_list:
        return None
    pos_by_driver = {p["driver_number"]: p["position"] for p in positions_list}
    # 70% pick from top 10, 30% from rest
    top10 = [p for p in positions_list if p["position"] <= 10]
    rest = [p for p in positions_list if p["position"] > 10]
    if random.random() < 0.70 and top10:
        pool = top10
    else:
        pool = rest if rest else positions_list
    p = random.choice(pool)
    driver_number = p["driver_number"]
    current_pos = p["position"]
    delta = random.randint(-2, 2)
    target = max(1, min(20, current_pos + delta))
    return (driver_number, target)


def smart_ai_pick(
    positions_list: list[dict],
    qualifying_order: list[dict],
    drivers_list: list[dict],
) -> Optional[tuple[int, int]]:
    """
    Uses qualifying position, current position, pole-to-win tendency, and car strength
    to score (driver, target_position) and pick with weighted random.
    """
    if not positions_list:
        return None
    current_pos_by_driver = {p["driver_number"]: p["position"] for p in positions_list}
    qualy_pos_by_driver = {}
    for q in qualifying_order:
        qualy_pos_by_driver[q["driver_number"]] = q["position"]
    drivers_by_num = {d["driver_number"]: d for d in (drivers_list or [])}

    candidates: list[tuple[int, int, float]] = []  # (driver_number, target_pos, score)
    for p in positions_list:
        dn = p["driver_number"]
        current_pos = p["position"]
        qualy_pos = qualy_pos_by_driver.get(dn, current_pos)
        team_str = _team_strength(drivers_by_num.get(dn, {}))
        pole_bonus = _pole_to_win(dn)

        for target_pos in range(1, 21):
            # Realism: prefer target near current (or near qualy for top drivers)
            move = abs(target_pos - current_pos)
            realism = 1.0 / (1.0 + move)
            # Qualifying: if target is close to qualy position, boost
            qualy_aligned = 1.0 / (1.0 + abs(target_pos - qualy_pos))
            score = realism * 2.0 + qualy_aligned * team_str
            if target_pos == 1:
                score += pole_bonus * 1.5
            candidates.append((dn, target_pos, score))

    if not candidates:
        return None
    total = sum(s for _, _, s in candidates)
    r = random.uniform(0, total)
    for dn, target_pos, score in candidates:
        r -= score
        if r <= 0:
            return (dn, target_pos)
    dn, target_pos, _ = candidates[-1]
    return (dn, target_pos)
