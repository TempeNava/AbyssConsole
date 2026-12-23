#!/bin/sh
# Installs or updates abyssconsole for the current user. No root needed.
#   curl -fsSL https://raw.githubusercontent.com/TempeNava/AbyssConsole/main/install.sh | sh
set -eu

REPO="${ABYSSCONSOLE_REPO:-TempeNava/AbyssConsole}"
TARBALL="${ABYSSCONSOLE_TARBALL:-https://github.com/$REPO/archive/refs/heads/main.tar.gz}"  # a file:// path works for testing
DEST="$HOME/.local/share/abyssconsole"
BIN="$HOME/.local/bin"

for tool in python3 systemctl podman tar curl; do
  command -v "$tool" >/dev/null 2>&1 || { echo "Missing: $tool. Install it first, then run this again." >&2; exit 1; }
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 8))' || { echo "Python 3.8 or newer is needed." >&2; exit 1; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
echo "Downloading abyssconsole..."
case "$TARBALL" in
  file://*) cp "${TARBALL#file://}" "$tmp/src.tar.gz" ;;
  *) curl -fsSL "$TARBALL" -o "$tmp/src.tar.gz" ;;
esac
mkdir "$tmp/src"
tar -xzf "$tmp/src.tar.gz" -C "$tmp/src" --strip-components=1
[ -d "$tmp/src/abyssconsole" ] || { echo "That download does not contain abyssconsole." >&2; exit 1; }

mkdir -p "$DEST" "$BIN"
rm -rf "${DEST:?}/abyssconsole"
cp -r "$tmp/src/abyssconsole" "$DEST/abyssconsole"
cat > "$BIN/abyssconsole" <<EOF
#!/bin/sh
PYTHONPATH="$DEST" exec python3 -m abyssconsole "\$@"
EOF
chmod +x "$BIN/abyssconsole"

case ":$PATH:" in
  *":$BIN:"*) ;;
  *) echo "Note: add $BIN to your PATH, for example: echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.bashrc" ;;
esac

# Take over an install from the old name. The old settings folder stays: server files may still point into it.
if [ -f "$HOME/.config/systemd/user/lodestone.service" ]; then
  if [ -d "$HOME/.config/lodestone" ] && [ ! -e "$HOME/.config/abyssconsole" ]; then
    cp -a "$HOME/.config/lodestone" "$HOME/.config/abyssconsole"
  fi
  systemctl --user disable --now lodestone || true
  rm -rf "$HOME/.config/systemd/user/lodestone.service" "$HOME/.local/share/lodestone" "$BIN/lodestone"
fi

# stdin is the script when piped from curl, so ask questions on the terminal
if [ -r /dev/tty ] && [ -z "${ABYSSCONSOLE_PASSWORD:-}" ]; then
  "$BIN/abyssconsole" setup < /dev/tty
else
  "$BIN/abyssconsole" setup
fi
