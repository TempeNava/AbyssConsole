"""What the "new server" wizard offers: modpacks from Modrinth and CurseForge, and Minecraft versions."""
import json
import os
import re
import urllib.parse
import urllib.request

from . import config
from .icons import MANIFEST
from .util import ApiError

MODRINTH = os.environ.get("ABYSSCONSOLE_MODRINTH_API", "https://api.modrinth.com/v2")
CURSEFORGE = os.environ.get("ABYSSCONSOLE_CURSEFORGE_API", "https://api.curseforge.com/v1")
ICON_HOSTS = ("https://cdn.modrinth.com/", "https://media.forgecdn.net/")  # the only pictures the page may load
LOADERS = {"forge": 1, "fabric": 4, "neoforge": 6}  # CurseForge's numbers
MC = re.compile(r"^\d+\.\d+(\.\d+)?$")


def _get(url, headers=None):
    request = urllib.request.Request(url, headers={"User-Agent": "abyssconsole (github.com/TempeNava/AbyssConsole)", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise ApiError(502, "CurseForge refused the API key." if e.code == 403 else f"The pack site answered with error {e.code}.")
    except (OSError, ValueError):
        raise ApiError(502, "Could not reach the pack site. Is the laptop online?")


def _icon(url):
    return url if str(url).startswith(ICON_HOSTS) else ""


def _newest_first(versions):
    return sorted({v for v in versions if MC.match(v)}, key=lambda v: [int(x) for x in v.split(".")], reverse=True)


def search(source, query, version="", loader=""):
    query = query.strip()[:80]
    version = version if MC.match(version) else ""
    loader = loader if loader in LOADERS else ""
    if source == "curseforge":
        return _curseforge(query, version, loader)
    facets = [["project_type:modpack"], ["server_side!=unsupported"]]
    facets += [[f"versions:{version}"]] if version else []
    facets += [[f"categories:{loader}"]] if loader else []
    url = f"{MODRINTH}/search?" + urllib.parse.urlencode({"query": query, "facets": json.dumps(facets), "limit": 20,
                                                           "index": "relevance" if query else "downloads"})
    return [{"url": h["slug"], "title": h["title"], "text": h.get("description", ""), "downloads": h.get("downloads", 0),
             "author": h.get("author", ""), "icon": _icon(h.get("icon_url")), "versions": _newest_first(h.get("versions", [])),
             "loaders": [c for c in h.get("categories", []) if c in (*LOADERS, "quilt")]} for h in _get(url).get("hits", [])]


def _curseforge(query, version, loader):
    key = config.load().get("cf_key", "")
    if not key:
        raise ApiError(400, "CurseForge needs an API key. Add it under Settings.")
    params = {"gameId": 432, "classId": 4471, "searchFilter": query, "sortField": 2, "sortOrder": "desc", "pageSize": 20}
    if version:
        params["gameVersion"] = version
    if loader:
        params["modLoaderType"] = LOADERS[loader]
    found = []
    for mod in _get(f"{CURSEFORGE}/mods/search?" + urllib.parse.urlencode(params), {"x-api-key": key}).get("data", []):
        files = mod.get("latestFilesIndexes", [])
        page = (mod.get("links") or {}).get("websiteUrl") or f"https://www.curseforge.com/minecraft/modpacks/{mod['slug']}"
        found.append({"url": page, "title": mod["name"], "text": mod.get("summary", ""), "downloads": mod.get("downloadCount", 0),
                      "author": (mod.get("authors") or [{}])[0].get("name", ""), "icon": _icon((mod.get("logo") or {}).get("thumbnailUrl")),
                      "versions": _newest_first(f.get("gameVersion", "") for f in files),
                      "loaders": sorted({name for name, n in LOADERS.items() for f in files if f.get("modLoader") == n})})
    return found


def versions():
    """Released Minecraft versions, newest first."""
    listed = _get(MANIFEST).get("versions", [])
    return [v["id"] for v in listed if v.get("type", "release") == "release" and MC.match(v["id"])]
