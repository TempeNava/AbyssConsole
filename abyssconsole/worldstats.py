"""Numbers from the world itself: the stat files Minecraft keeps for every player."""
import json
import re
import zipfile
from functools import lru_cache

WALK = ("walk", "sprint", "swim", "fly", "aviate", "boat", "horse", "minecart", "pig", "strider",
        "crouch", "climb", "walk_on_water", "walk_under_water")
# what the "records" list shows: key, label
RECORDS = [("play", "Most time played"), ("deaths", "Most deaths"), ("kills", "Most mobs killed"), ("mined", "Most blocks mined"),
           ("walked_km", "Furthest travelled"), ("jumps", "Most jumps"), ("advancements", "Most advancements")]


def _read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1000)
def _jar_advancements(path, mtime):
    """Advancements in a mod jar that the game shows on screen. The rest are hidden triggers."""
    found = set()
    try:
        with zipfile.ZipFile(path) as jar:
            for entry in jar.namelist():
                m = re.fullmatch(r"data/([^/]+)/advancements?/(.+)\.json", entry)
                if m and b'"display"' in jar.read(entry):
                    found.add(f"{m[1]}:{m[2]}")
    except (OSError, zipfile.BadZipFile):
        pass
    return frozenset(found)


def leaderboard(server):
    """{"players": [...], "totals": {...}, "records": [...]}. Empty lists when the world has no stats yet."""
    names = {}
    cache = _read(server.data / "usercache.json")
    for entry in cache if isinstance(cache, list) else []:
        names[entry.get("uuid")] = entry.get("name")
    # shortcut: advancements added by datapacks, KubeJS or jars inside jars are not counted; read those if a pack needs it
    shown = frozenset().union(*(_jar_advancements(str(j), j.stat().st_mtime) for j in (server.data / "mods").glob("*.jar")))
    players = []
    for f in sorted((server.data / "world" / "stats").glob("*.json")):
        s = _read(f).get("stats", {})
        c = s.get("minecraft:custom", {})
        done = [k for k, v in _read(server.data / "world" / "advancements" / f.name).items()
                if isinstance(v, dict) and v.get("done") and "recipe" not in k  # recipe unlocks are not advancements
                and (k.startswith("minecraft:") or k in shown)]
        players.append({
            "name": names.get(f.stem, f.stem[:8]),
            "play": c.get("minecraft:play_time", c.get("minecraft:play_one_minute", 0)) // 20,  # ticks to seconds
            "deaths": c.get("minecraft:deaths", 0), "kills": c.get("minecraft:mob_kills", 0),
            "mined": sum(s.get("minecraft:mined", {}).values()), "crafted": sum(s.get("minecraft:crafted", {}).values()),
            "walked_km": round(sum(c.get(f"minecraft:{k}_one_cm", 0) for k in WALK) / 100000, 1),
            "jumps": c.get("minecraft:jump", 0), "advancements": len(done), "saved": int(f.stat().st_mtime),
        })
    players.sort(key=lambda p: -p["play"])
    totals = {k: sum(p[k] for p in players) for k in ("play", "deaths", "kills", "mined", "crafted", "walked_km", "jumps")}
    records = [{"label": label, "name": best["name"], "value": best[key]}
               for key, label in RECORDS for best in [max(players, key=lambda p: p[key], default=None)] if best and best[key]]
    return {"players": players, "totals": totals, "records": records}
