"""Looking into and editing what players carry: inventory, ender chest, mod slots and backpacks."""
import copy
import hashlib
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
            size = node["Size"][1] if key == "Items" and node.get("Size", [0])[0] == 3 else 0
            if items or size or (not path and key in SLOTS):
                title = TITLES.get(key) if not path else " ".join(filter(None, [label.title(), "slots" if label else "Contents"]))
                out.append({"title": title, "kind": key if not path else "other", "file": file, "path": path + [key], "size": min(size, 270),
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
    if item["id"].endswith("shulker_box"):
        for section in item["inside"]:
            section["size"] = section["size"] or 27
    return item


def read(server, uuid):
    files = _paths(server, uuid)
    packs = _backpacks(_load(files["backpacks"])) if files["backpacks"].is_file() else {}
    root = _load(files["player"])
    sections = _sections(root, [], "player", packs)
    order = {"Inventory": 0, "EnderItems": 1}
    sections.sort(key=lambda s: order.get(s["kind"], 2))
    return {"sections": sections, "undo": _undo_record(files) is not None}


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


def _count_key(item):
    return "realCount" if "realCount" in item else "Count" if "Count" in item else "count"


def _set_count(item, count):
    for key in ("Count", "count", "realCount"):
        if key in item:
            item[key][1] = min(count, 127) if key == "Count" else count


def _slot(item):
    return item.get("Slot", [1, None])[1]


def _rest(item):
    """What makes two stacks the same thing."""
    return {k: v for k, v in item.items() if k not in ("Slot", "Count", "count", "realCount")}


def _plain_slots(path):
    return {"Inventory": [*range(36), 100, 101, 102, 103, -106], "EnderItems": [*range(27)]}.get(path[0]) if len(path) == 1 else None


def _find(sections, file, path):
    for section in sections:
        if section["file"] == file and section["path"] == path:
            return section
        for item in section["items"]:
            if found := _find(item["inside"], file, path):
                return found


class _Edit:
    """The files one change touches, loaded once and written together."""

    def __init__(self, server, uuid):
        self.server, self.uuid, self.files = server, uuid, _paths(server, uuid)
        self.roots, self.packs = {}, None
        self.first = None  # which file to write first

    def root(self, file):
        if file not in self.files or not self.files[file].is_file():
            raise ApiError(400, "Bad request.")
        if file not in self.roots:
            _must_be_safe(self.server, self.uuid, file)
            self.roots[file] = _load(self.files[file])
        return self.roots[file]

    def stacks(self, file, path):
        """The list at `path`, as [element type, items]."""
        if not isinstance(path, list) or not path:
            raise ApiError(400, "Bad request.")
        node = _walk(self.root(file), path)
        if node[0] != nbt.LIST or node[1][0] not in (nbt.COMPOUND, 0):
            raise ApiError(400, "Items cannot be put there.")
        return node[1]

    def item(self, file, path, item_id):
        """(list, item, listing of the item) for the stack the browser is talking about."""
        if not isinstance(path, list) or not path or type(path[-1]) is not int:
            raise ApiError(400, "Bad request.")
        stacks, node = self.stacks(file, path[:-1]), _walk(self.root(file), path)[1]
        if not _is_item(node) or node["id"][1] != item_id:
            raise ApiError(409, "The inventory changed meanwhile. Reload it.")
        if self.packs is None:
            packs = self.files["backpacks"]
            self.packs = _backpacks(_load(packs)) if packs.is_file() else {}
        return stacks, node, _item(node, path, file, self.packs, 0)

    def slots(self, file, path):
        """Slot numbers that exist in the list at `path`."""
        self.stacks(file, path)
        if file == "player" and _plain_slots(path):
            return _plain_slots(path)
        sections = read(self.server, self.uuid)["sections"]
        section = _find(sections, file, path)
        return list(range(section["size"])) if section else []

    def free_slot(self, file, path):
        used = {_slot(c) for c in self.stacks(file, path)[1]}
        usable = self.slots(file, path)
        if file == "player" and path == ["Inventory"]:
            usable = range(36)  # never put things on the head by accident
        slot = next((s for s in usable if s not in used), None)
        if slot is None:
            raise ApiError(409, "No free slot there.")
        return slot

    def put(self, stacks, file, path, item, slot):
        """`stacks` is looked up before anything is removed, so shifting positions cannot point it elsewhere."""
        byte_slots = (file == "player" and _plain_slots(path)) or path[-2:] == ["BlockEntityTag", "Items"]
        kind = 1 if byte_slots else (stacks[1][0].get("Slot", [3])[0] if stacks[1] else 3)
        item["Slot"] = [kind, slot]
        if file == "player" and "realCount" in item:  # only backpacks hold oversized stacks
            count = item.pop("realCount")[1]
            if count > 64:
                raise ApiError(409, "That stack is over 64. Split it first.")
            item["Count"] = [1, count]
        stacks[0] = nbt.COMPOUND  # an empty list is stored with no element type
        stacks[1].append(item)

    def save(self):
        written = {}
        # destination first: a crash in between duplicates an item rather than losing it
        for file in sorted(self.roots, key=lambda f: f != self.first):
            target, data = self.files[file], nbt.dumps(self.roots[file])
            if data == nbt.dumps(_load(target)):
                continue
            shutil.copy2(target, target.with_name(target.name + ".before-panel"))  # one step of undo
            _replace(target, data)
            written[file] = hashlib.sha256(data).hexdigest()
        if written:
            _undo_path(self.files).write_text(json.dumps(written))


def _replace(target, data):
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_bytes(data)
    shutil.copystat(target, tmp)
    os.utime(tmp)
    tmp.replace(target)


def _undo_path(files):
    return files["player"].with_name(files["player"].name + ".panel-undo")


def _undo_record(files):
    """Files of the last change, only while nobody else (the game) has written them since."""
    try:
        record = json.loads(_undo_path(files).read_text())
        if record and all(hashlib.sha256(files[f].read_bytes()).hexdigest() == digest for f, digest in record.items()):
            return record
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    return None


def _undo(server, uuid, files):
    record = _undo_record(files)
    if record is None:
        raise ApiError(409, "Nothing to undo. The game may have saved since your last change.")
    for file in record:
        _must_be_safe(server, uuid, file)
    for file in record:
        _replace(files[file], files[file].with_name(files[file].name + ".before-panel").read_bytes())
    _undo_path(files).unlink()


def change(server, uuid, body):
    """action: set, remove, add, move, split, duplicate, sort or undo."""
    action, file, path = body.get("action"), body.get("file", "player"), body.get("path")
    edit = _Edit(server, uuid)
    if action == "undo":
        return _undo(server, uuid, edit.files)
    count = body.get("count", 1)
    if action in ("set", "add", "split") and not (type(count) is int and 1 <= count <= 64):
        raise ApiError(400, "Count: 1 to 64.")
    if action == "add":
        item_id = str(body.get("id", "")).strip().lower()
        item_id = item_id if ":" in item_id else f"minecraft:{item_id}"
        if not ITEM_ID.match(item_id):
            raise ApiError(400, "Give an item id like minecraft:bread.")
        slot = body.get("slot")
        if slot is None:
            slot = edit.free_slot(file, path)
        elif type(slot) is not int or slot not in edit.slots(file, path) or any(_slot(c) == slot for c in edit.stacks(file, path)[1]):
            raise ApiError(409, "That slot is not free. Reload the inventory.")
        modern = _load(edit.files["player"]).get("DataVersion", [3, 0])[1] >= 3837  # 1.20.5 renamed Count
        edit.put(edit.stacks(file, path), file, path, {"id": [nbt.STRING, item_id], **({"count": [3, count]} if modern else {"Count": [1, count]})}, slot)
    elif action in ("set", "remove", "split", "duplicate"):
        stacks, item, listed = edit.item(file, path, body.get("id"))
        if action == "remove":
            del stacks[1][path[-1]]
        elif action == "set":
            _set_count(item, count)
        else:
            if "contentsUuid" in item.get("tag", [0, {}])[1]:
                raise ApiError(409, "A backpack cannot be copied or split: the copies would share their contents.")
            other = copy.deepcopy(item)
            if action == "split":
                have = item[_count_key(item)][1]
                if count >= have:
                    raise ApiError(400, "Take fewer than the stack holds.")
                _set_count(item, have - count)
                _set_count(other, count)
            edit.put(stacks, file, path[:-1], other, edit.free_slot(file, path[:-1]))
    elif action == "move":
        _move(edit, file, path, body.get("id"), body.get("to"))
    elif action == "sort":
        if file != "player" or path not in (["Inventory"], ["EnderItems"]):
            raise ApiError(400, "Only the inventory and ender chest can be sorted.")
        stacks = edit.stacks(file, path)
        first = 9 if path == ["Inventory"] else 0  # the hotbar stays as the player arranged it
        loose = sorted((c for c in stacks[1] if first <= (_slot(c) or 0) < first + 27), key=lambda c: (c["id"][1], -c[_count_key(c)][1]))
        for slot, item in enumerate(loose, first):
            item["Slot"] = [1, slot]
    else:
        raise ApiError(400, "Unknown action.")
    edit.save()


def _move(edit, file, path, item_id, to):
    """Drag and drop: into a free slot, or onto another stack (merge when equal, else swap)."""
    if not isinstance(to, dict):
        raise ApiError(400, "Bad request.")
    to_file, to_path, slot = to.get("file", "player"), to.get("path"), to.get("slot")
    stacks, item, listed = edit.item(file, path, item_id)
    target = edit.stacks(to_file, to_path)
    if _find(listed["inside"], to_file, to_path):
        raise ApiError(409, "A container cannot go inside itself.")
    other = None
    if slot is not None:
        other = next((c for c in target[1] if _slot(c) == slot and _is_item(c)), None)
        if other is None and (type(slot) is not int or slot not in edit.slots(to_file, to_path)):
            raise ApiError(400, "There is no such slot.")
    if other is item:
        return
    home, home_path = _slot(item), path[:-1]
    if other is None:
        if slot is None:
            slot = edit.free_slot(to_file, to_path)
    elif _rest(other) == _rest(item) and not {"tag", "components"} & item.keys():  # tools and containers never merge
        a, b = item[_count_key(item)][1], other[_count_key(other)][1]
        if b < 64:
            _set_count(other, min(64, a + b))
            if a + b > 64:
                _set_count(item, a + b - 64)
            else:
                del stacks[1][path[-1]]
            edit.first = to_file
            return
    if other is not None:
        _, _, other_listed = edit.item(to_file, to_path + [next(i for i, c in enumerate(target[1]) if c is other)], other["id"][1])
        if _find(other_listed["inside"], file, home_path):
            raise ApiError(409, "A container cannot go inside itself.")
    del stacks[1][path[-1]]
    if other is not None:
        del target[1][next(i for i, c in enumerate(target[1]) if c is other)]
    edit.first = to_file
    edit.put(target, to_file, to_path, item, slot)
    if other is not None:
        edit.put(stacks, file, home_path, other, home)
