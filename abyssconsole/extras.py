"""The three optional mods (BlueMap, voice chat, Chunky), switched on or off on an existing server."""
import time

from . import config, packs, quadlet
from .util import ApiError, ctl

PORTS = {"bluemap": "8100:8100", "voice": "24454:24454/udp"}
EXCLUDE = {"bluemap": "bluemap", "voice": "voicechat", "chunky": "chunky"}  # to drop a CurseForge/Modrinth pack's own copy


def _jars(server, key):
    tokens = packs.ADDONS[key][1]
    return [j for folder in ("mods", "plugins") for j in (server.data / folder).glob("*.jar*")
            if packs.mod_token(j.name.removesuffix(".disabled")) in tokens and j.name.endswith((".jar", ".disabled"))]


def _asked(server):
    return [e for e in server.env.get("MODRINTH_PROJECTS", "").split(",") if e]


def read(server):
    asked = {e.split("?")[0] for e in _asked(server)}
    return {key: project in asked or any(j.suffix == ".jar" for j in _jars(server, key))
            for key, (project, _) in packs.ADDONS.items()}


def save(server, wanted):
    """Only the switches that differ from now are acted on."""
    now = read(server)
    for key, (project, _) in packs.ADDONS.items():
        if key not in wanted or bool(wanted[key]) == now[key]:
            continue
        if server.kind == "VANILLA":
            raise ApiError(400, "A vanilla server cannot run mods. Make a Paper or Fabric server for these.")
        _switch(server, key, project, bool(wanted[key]))
    ctl("daemon-reload")


def _switch(server, key, project, on):
    asked = [e for e in _asked(server) if e.split("?")[0] != project]
    text = server.file.read_text()
    if key in PORTS:
        line = f"PublishPort={PORTS[key]}"
        text = text.replace(line + "\n", "")
        if on:
            text = text.replace("[Container]\n", f"[Container]\n{line}\n", 1)
        server.file.write_text(text)
    if on:
        off = _jars(server, key)
        if off:  # a switched-off copy is there: switch it back on instead of downloading
            off[0].rename(off[0].with_name(off[0].name.removesuffix(".disabled")))
        else:
            asked.append(packs.fit_java(project + "?", server.java, server.mc_version()))
            quadlet.set_env(server.file, "MODRINTH_DOWNLOAD_DEPENDENCIES", "required")
        conf = packs.bluemap_conf(server.data, server.plugins)
        if key == "bluemap" and not conf.exists():
            conf.parent.mkdir(parents=True, exist_ok=True)
            conf.write_text("accept-download: true\n")
    else:
        for jar in _jars(server, key):  # moved, not erased: a pack's own copy cannot always be downloaded again
            bin_ = config.TRASH / f"files-{time.strftime('%F-%H%M%S')}-{key}"
            bin_.mkdir(parents=True, exist_ok=True)
            jar.replace(bin_ / jar.name)
    for kind, variable in (("AUTO_CURSEFORGE", "CF_EXCLUDE_MODS"), ("MODRINTH", "MODRINTH_EXCLUDE_FILES")):
        if server.kind == kind:  # otherwise the pack downloads its own copy again
            entries = [e for e in server.env.get(variable, "").split(",") if e and not e.startswith(EXCLUDE[key])]
            value = ",".join(entries + [EXCLUDE[key] + ("-pregenerator-forge" if key == "chunky" and kind == "AUTO_CURSEFORGE" else "-" if key == "chunky" else "")])
            server.env[variable] = value
            quadlet.set_env(server.file, variable, value)
    server.env["MODRINTH_PROJECTS"] = ",".join(asked)
    server.edit_env("MODRINTH_PROJECTS", ",".join(asked))
