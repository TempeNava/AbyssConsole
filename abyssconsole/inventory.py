"""Looking into and editing what players carry: inventory, ender chest, mod slots and backpacks."""
import json
import os
import re
import shutil

from . import jobs, nbt, players
from .util import ApiError

ITEM_ID = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_./-]+$")
UUID = re.compile(r"^[0-9a-f-]{36}$")
SLOTS = {"Inventory": range(36), "EnderItems": range(27)}  # where new items can be put
TITLES = {"Inventory": "Inventory", "EnderItems": "Ender chest"}


def _is_item(c):
    return (isinstance(c, dict) and c.get("id", [0, ""])[0] == nbt.STRING and ":" in c["id"][1]
            and ("Count" in c or "count" in c))


def _names(server):
    try:
        return {e["uuid"]: e["name"] for e in json.loads((server.data / "usercache.json").read_text())}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def who(server):
    names = _names(server)
    files = sorted((server.data / "world/playerdata").glob("*.dat"), key=lambda f: -f.stat().st_mtime)
    return [{"uuid": f.stem, "name": names.get(f.stem, f.stem[:8]), "saved": int(f.stat().st_mtime)}
            for f in files if UUID.match(f.stem)]


def _paths(server, uuid):
    if not UUID.match(uuid) or not (server.data / f"world/playerdata/{uuid}.dat").is_file():
        raise ApiError(404, "No saved data for that player.")
    return {"player": server.data / f"world/playerdata/{uuid}.dat",
            "backpacks": server.data / "world/data/sophisticatedbackpacks.dat"}


def _load(path):
    try:
        return nbt.loads(path.read_bytes())
    except (OSError, ValueError, EOFError) as e:
        raise ApiError(400, f"Could not read {path.name}: {e}")


def _backpacks(root):
    """Sophisticated Backpacks keeps contents in a world file: uuid -> path to that backpack's contents."""
    found = {}
    try:
        entries = root["data"][1]["backpackContents"][1][1]
        for i, entry in enumerate(entries):
            found[entry["uuid"][1]] = (entry["contents"][1], ["data", "backpackContents", i, "contents"])
    except (KeyError, IndexError, TypeError):
        pass
    return found


def _sections(node, path, file, packs, label="", depth=0):
    """Every list of item stacks below `node`."""
    if depth > 12 or not isinstance(node, dict):
        return []
    if "Identifier" in node:  # Curios: says which kind of slot this is
        label = str(node["Identifier"][1])
    out = []
    for key, (kind, value) in node.items():
        if kind == nbt.COMPOUND:
            out += _sections(value, path + [key], file, packs, label, depth + 1)
        elif kind == nbt.LIST and (value[0] == nbt.COMPOUND or not path and key in SLOTS):
            items = [(i, c) for i, c in enumerate(value[1]) if _is_item(c)]
            if items or (not path and key in SLOTS):
                title = TITLES.get(key) if not path else " ".join(filter(None, [label.title(), "slots" if label else "Contents"]))
                out.append({"title": title, "kind": key if not path else "other", "file": file, "path": path + [key],
                            "items": [_item(c, path + [key, i], file, packs, depth) for i, c in items]})
            else:
                for i, c in enumerate(value[1]):
                    out += _sections(c, path + [key, i], file, packs, label, depth + 1)
    return out


def _item(c, path, file, packs, depth):
    count = c.get("realCount", c.get("Count", c.get("count")))[1]
    item = {"id": c["id"][1], "count": count, "slot": c.get("Slot", [1, None])[1], "file": file, "path": path, "inside": []}
    tag = c.get("tag", c.get("components"))
    if tag and tag[0] == nbt.COMPOUND:
        item["inside"] = _sections(tag[1], path + ["tag" if "tag" in c else "components"], file, packs, depth=depth + 1)
        ref = tag[1].get("contentsUuid")
        if ref and ref[1] in packs and depth < 6:
            contents, where = packs[ref[1]]
            item["inside"] += _sections(contents, where, "backpacks", packs, depth=depth + 1)
    return item


def read(server, uuid):
    files = _paths(server, uuid)
    packs = _backpacks(_load(files["backpacks"])) if files["backpacks"].is_file() else {}
    root = _load(files["player"])
    sections = _sections(root, [], "player", packs)
    order = {"Inventory": 0, "EnderItems": 1}
    sections.sort(key=lambda s: order.get(s["kind"], 2))
    return {"sections": sections}


def _walk(root, path):
    """The compound or list that `path` leads to."""
    node = [nbt.COMPOUND, root]
    try:
        for step in path:
            if node[0] == nbt.COMPOUND and isinstance(step, str):
                node = node[1][step]
            elif node[0] == nbt.LIST and type(step) is int and step >= 0:
                node = [node[1][0], node[1][1][step]]
            else:
                raise KeyError
    except (KeyError, IndexError):
        raise ApiError(409, "The inventory changed meanwhile. Reload it.")
    return node


def _must_be_safe(server, uuid, file):
    """The game overwrites these files from memory, so edits only stick when it does not hold them."""
    if jobs.is_busy(server.name):
        raise ApiError(409, "A task is running on this server. Wait for it to finish.")
    state = server.state()
    if state in ("inactive", "failed"):
        return
    if file == "backpacks":
        raise ApiError(409, "Stop the server to change what is inside this backpack.")
    online = players.online(server) if state == "active" else None
    if online is None:
        raise ApiError(409, "The server is starting or stopping. Try again in a moment.")
    name = _names(server).get(uuid)
    if not name or name in online["names"]:
        raise ApiError(409, "That player is online. Ask them to leave first, or the game undoes the change.")


def change(server, uuid, body):
    """action: "set" (count), "remove" or "add" (id, count, into Inventory or the ender chest)."""
    action, file, path = body.get("action"), body.get("file", "player"), body.get("path")
    files = _paths(server, uuid)
    if file not in files or not isinstance(path, list) or not files[file].is_file():
        raise ApiError(400, "Bad request.")
    _must_be_safe(server, uuid, file)
    root = _load(files[file])
    count = body.get("count", 1)
    if action != "remove" and not (type(count) is int and 1 <= count <= 64):
        raise ApiError(400, "Count: 1 to 64.")
    if action == "add":
        item_id = str(body.get("id", "")).strip().lower()
        item_id = item_id if ":" in item_id else f"minecraft:{item_id}"
        if file != "player" or len(path) != 1 or path[0] not in SLOTS or not ITEM_ID.match(item_id):
            raise ApiError(400, "Give an item id like minecraft:bread. Items can be added to the inventory or ender chest.")
        stacks = _walk(root, path)[1]  # [element type, items]
        used = {c.get("Slot", [1, None])[1] for c in stacks[1]}
        slot = next((s for s in SLOTS[path[0]] if s not in used), None)
        if slot is None:
            raise ApiError(409, "No free slot there.")
        modern = root.get("DataVersion", [3, 0])[1] >= 3837  # 1.20.5 renamed Count
        stacks[0] = nbt.COMPOUND  # an empty list is stored with no element type
        stacks[1].append({"Slot": [1, slot], "id": [nbt.STRING, item_id], **({"count": [3, count]} if modern else {"Count": [1, count]})})
    elif action in ("set", "remove"):
        if not path or type(path[-1]) is not int:
            raise ApiError(400, "Bad request.")
        stacks = _walk(root, path[:-1])
        item = _walk(root, path)[1]
        if stacks[0] != nbt.LIST or not _is_item(item) or item["id"][1] != body.get("id"):
            raise ApiError(409, "The inventory changed meanwhile. Reload it.")
        if action == "remove":
            del stacks[1][1][path[-1]]
        else:
            for key in ("Count", "count", "realCount"):
                if key in item:
                    item[key][1] = count
    else:
        raise ApiError(400, "Unknown action.")
    target = files[file]
    shutil.copy2(target, target.with_name(target.name + ".before-panel"))  # one step of undo
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_bytes(nbt.dumps(root))
    shutil.copystat(target, tmp)
    os.utime(tmp)
    tmp.replace(target)
