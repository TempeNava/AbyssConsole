"""Reading and editing Quadlet .container files (the systemd units that run each server)."""
import re


def env_line(key, value):
    escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'Environment="{key}={escaped}"'


def parse_env(text):
    """All Environment= lines as a dict. Handles both quoted and unquoted lines."""
    env = {}
    for m in re.finditer(r'^Environment=(?:"([^"=]+)=(.*)"|([^"=\s]+)=(.*))$', text, re.M):
        key, value = (m[1], m[2]) if m[1] else (m[3], m[4].strip('"'))
        env[key] = value.replace('\\"', '"').replace("\\\\", "\\")
    return env


def _env_pattern(key):
    return re.compile(r'^Environment=(?:"%s=.*"|%s=.*)$' % (re.escape(key), re.escape(key)), re.M)


def set_env(path, key, value, create=True):
    """Change an existing Environment= line, or add one. Returns False if it was missing and create is off."""
    text = path.read_text()
    pattern, line = _env_pattern(key), env_line(key, value)
    if pattern.search(text):
        text = pattern.sub(lambda m: line, text)
    elif create:
        text = text.replace("[Container]\n", "[Container]\n" + line + "\n", 1)
    else:
        return False
    path.write_text(text)
    return True


def remove_env(path, key):
    text = path.read_text()
    pattern = re.compile(r'^Environment=(?:"%s=.*"|%s=.*)\n' % (re.escape(key), re.escape(key)), re.M)
    path.write_text(pattern.sub("", text))


def set_game_port(path, port):
    """Change the host port that leads to Minecraft."""
    text = re.sub(r"^(PublishPort=(?:[\d.]+:)?)\d+(:25565)\b", lambda m: f"{m[1]}{port}{m[2]}", path.read_text(), flags=re.M)
    path.write_text(text)


def set_boot(path, enabled):
    """Turn 'start when the laptop boots' on or off."""
    text = re.sub(r"^\[Install\]\n(?:#?WantedBy=.*\n?)*", "", path.read_text(), flags=re.M).rstrip("\n") + "\n"
    path.write_text(text + ("\n[Install]\nWantedBy=default.target\n" if enabled else ""))


def render(name, image, env, ports, boot, env_file=None):
    """Text of a new .container file. `ports` is a list of (host, container, is_udp)."""
    lines = ["[Unit]", f"Description={name} Minecraft server", "StartLimitIntervalSec=3600", "StartLimitBurst=5", "",
             "[Container]", f"ContainerName={name}", f"Image=docker.io/itzg/minecraft-server:{image}"]
    lines += [f"PublishPort={host}:{inner}" + ("/udp" if udp else "") for host, inner, udp in ports]
    lines.append(f"Volume=%h/{name}/data:/data:Z")
    if env_file:
        lines.append(f"EnvironmentFile={env_file}")
    lines += [env_line(k, v) for k, v in env.items()]
    # A crashed or frozen server is killed by the health check, then systemd starts it again.
    lines += ["StopTimeout=200", "HealthCmd=mc-health", "HealthStartPeriod=20m", "HealthInterval=1m",
              "HealthRetries=5", "HealthOnFailure=kill", "", "[Service]", "Restart=always", "RestartSec=15",
              "TimeoutStartSec=900", "TimeoutStopSec=240"]
    if boot:
        lines += ["", "[Install]", "WantedBy=default.target"]
    return "\n".join(lines) + "\n"
