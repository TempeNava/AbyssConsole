# AbyssConsole

A web panel and console tool for Minecraft modpack servers that run as rootless Podman containers
([itzg/minecraft-server](https://github.com/itzg/docker-minecraft-server)) under systemd. Python standard library only, no build step.

- See all your servers, start, stop and restart them, and see who is online, TPS, memory and disk
- Live console with command history, older logs and crash reports
- Create servers from a **server zip**, a **CurseForge** pack or a **Modrinth** pack (BlueMap, Voice Chat and Chunky are added for you)
- Backups: make, download, restore, with a disk-space check first
- Nightly backup and restart schedule, old backups cleaned up first
- Toggle game options, memory and Java flags; add mods, switch them on and off, open a mod's config
- A crashed server shows a plain-language reason
- Edit the server's config files in the browser (the old version is kept as `.bak`)
- Players: kick, ban, whitelist, operators
- Chunky pre-generation and BlueMap controls
- Update a server from a new zip, or pin a CurseForge/Modrinth version (a backup is made first)
- Delete a server (goes to `~/abyssconsole-trash` unless you choose permanent)
- **Statistics:** leaderboards from the world's own stat files (time played, deaths, mobs killed, blocks mined, distance, advancements) and records
- **Optional Discord link** ([mc-discord-status](https://github.com/TempeNava/mc-discord-status)): choose what the status card shows, crash pings, join feed,
  daily and weekly recap cards. The watcher also records activity, so the Statistics tab adds sessions, busiest hours, uptime, restarts, crashes and TPS history

## Install

On the machine that runs the servers (needs `python3`, `podman`, `systemctl`, `tar`, `curl`):

```sh
curl -fsSL https://raw.githubusercontent.com/TempeNava/AbyssConsole/main/install.sh | sh
```

It asks for a panel password, starts the panel on boot and prints the address (`http://localhost:8765`, and the Tailscale address if you have one).
To use it like an app: open the address in Chrome or Edge and choose "Install page as app".

Update with `abyssconsole self-update`. Remove with `abyssconsole uninstall` (your servers stay).

## Console commands

```
abyssconsole list                       all servers
abyssconsole status NAME                players, tps, disk
abyssconsole start|stop|restart NAME    (start/restart: --stop-others if another server uses the same ports)
abyssconsole logs NAME [-n 100]
abyssconsole cmd NAME say hello         run a game command
abyssconsole backup NAME                backups NAME lists them, restore NAME FILE restores one
abyssconsole download URL [--name f.zip]  download into ~/Downloads
abyssconsole create NAME --zip FILE --eula [--memory 9 --port 25565 --world w.tar.gz --mod a.jar]
abyssconsole create NAME --curseforge LINK --cf-key KEY --eula
abyssconsole create NAME --modrinth SLUG --eula
abyssconsole passwd | setup | serve | version
```

## Discord link

Open the Discord page in the panel, paste a webhook link and press Connect. AbyssConsole downloads the watcher, sets up one service per server and from then on edits its settings.
Both sides share `~/.config/mc-discord`. The watcher owns the activity numbers, AbyssConsole asks it for them (`mc-discord --stats`).
Without the watcher everything else works. Activity statistics only cover the time since the watcher was installed.
To use a fork of the watcher, set `ABYSSCONSOLE_BOT_URL` to its raw `mc-discord.py` link.

## Safety notes

- Everything is behind a password. Do not expose port 8765 to the internet; use Tailscale or your home network.
- Servers are found from Quadlet files in `~/.config/containers/systemd/`. Only one server runs at a time if they share ports.
- The CurseForge key is kept in `~/.config/abyssconsole/cf.env` (mode 600), not in the server files.

## Develop

```sh
ABYSSCONSOLE_BOT_URL=file:///path/to/mc-discord.py python3 tests/run_test.py      # API, CLI and installer against fake systemctl/podman
python3 tests/ui_test.py       # headless browser click-through (needs playwright)
```

Layout: `abyssconsole/` Python package (`api.py` lists every route, `web.py` is the HTTP server, one module per feature), `abyssconsole/static/` the interface (plain ES modules).
