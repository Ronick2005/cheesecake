#!/bin/bash
# Installs or updates Cheesecake on Ubuntu or Debian. Users, apps and settings are kept.
#
#   sudo bash cheesecake-install.sh [your.domain] [--portal | --no-portal]
#
#   your.domain   gives every public app https://APP.your.domain through a Cloudflare tunnel
#   --portal      puts the dashboard at https://portal.your.domain, so ch works from anywhere
#   --no-portal   turns that off again
#
# Built by installer/build.sh, which adds the program itself at the end of this file.
set -euo pipefail

BASE=/opt/cheesecake
DATA=/var/lib/cheesecake
CONFIG=/etc/cheesecake.env
UNIT=/etc/systemd/system/cheesecake.service

fail() { echo "$*" >&2; exit 1; }

parse_arguments() {
  DOMAIN="" PORTAL=keep
  for argument in "$@"; do
    case "$argument" in
      --portal) PORTAL=portal ;;
      --no-portal) PORTAL="" ;;
      -*) fail "Unknown option: $argument" ;;
      *) DOMAIN="$argument" ;;
    esac
  done
  if [ -n "$DOMAIN" ] && ! [[ "$DOMAIN" =~ ^([a-z0-9-]+\.)+[a-z]{2,}$ ]]; then
    fail "'$DOMAIN' is not a domain. Use lowercase, without https:// or a slash."
  fi
}

check_machine() {
  [ "$(id -u)" = 0 ] || fail "Run this with sudo."
  command -v docker >/dev/null || fail "Docker is not installed."
  docker info >/dev/null 2>&1 || fail "Docker is not running."
  local missing=()
  command -v git >/dev/null || missing+=(git)
  command -v ssh-keygen >/dev/null || missing+=(openssh-client)
  command -v python3 >/dev/null || missing+=(python3)
  python3 -c 'import ensurepip, venv' 2>/dev/null || missing+=(python3-venv)
  if [ ${#missing[@]} -gt 0 ]; then
    echo "Installing ${missing[*]}..."
    apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -y -q "${missing[@]}"
  fi
  python3 -c 'import sys, tarfile
sys.exit(sys.version_info < (3, 10) or not hasattr(tarfile, "data_filter"))' ||
    fail "Python 3.10 or newer with current updates is needed. Run: sudo apt update && sudo apt upgrade"
}

# Everything goes into a folder of its own first. The version that runs is not touched until the
# new one is complete.
unpack_release() {
  RELEASE="$BASE/releases/$(date +%Y%m%d-%H%M%S)"
  install -d -m 755 "$BASE" "$BASE/releases" "$RELEASE"
  payload | tar -xz -C "$RELEASE"
  echo "Installing the server's Python packages..."
  python3 -m venv "$RELEASE/venv"
  local pip=("$RELEASE/venv/bin/python" -m pip install --quiet --disable-pip-version-check)
  "${pip[@]}" --require-hashes -r "$RELEASE/requirements.txt"
  "${pip[@]}" --no-deps "$RELEASE"/wheels/*.whl
}

# Version 1 was called labd. Its files stay where they are, so it can be started again. The marker
# is written once the new version runs. Without it, an earlier attempt was cut short: start over.
carry_over_version_1() {
  [ -f /etc/labd.env ] && [ ! -e "$BASE/carried-over" ] || return 0
  echo "Carrying over your users, apps and settings..."
  FROM_VERSION_1=yes
  systemctl disable --now labd 2>/dev/null || true
  [ ! -e "$DATA" ] || mv "$DATA" "$DATA.$(date +%Y%m%d-%H%M%S)"
  sed '/^LAB_PACKAGE=/d; s/^LAB_/CHEESECAKE_/' /etc/labd.env > "$CONFIG"
  if [ -d /var/lib/labd ]; then
    cp -a /var/lib/labd "$DATA"
    [ ! -f "$DATA/labd.db" ] || mv "$DATA/labd.db" "$DATA/cheesecake.db"
  fi
}

write_settings() {
  install -d -m 700 "$DATA"
  [ -f "$CONFIG" ] || cat > "$CONFIG" <<'SETTINGS'
CHEESECAKE_BIND=0.0.0.0
CHEESECAKE_PORT=7070
CHEESECAKE_APP_PORT_MIN=9000
CHEESECAKE_APP_PORT_MAX=9199
CHEESECAKE_APP_MEMORY=512m
CHEESECAKE_APP_CPUS=1
CHEESECAKE_MAX_UPLOAD_MB=300

# Who can create an account:
#   approval  anyone, but a server admin approves each new tenant before it can deploy
#   open      anyone, with no approval
#   closed    only people with an invite link
CHEESECAKE_SIGNUP=approval
CHEESECAKE_TENANT_MAX_APPS=10

# Signing in with GitHub or Google. docs/sign-in.md says where to get these.
#CHEESECAKE_GITHUB_CLIENT_ID=
#CHEESECAKE_GITHUB_CLIENT_SECRET=
#CHEESECAKE_GOOGLE_CLIENT_ID=
#CHEESECAKE_GOOGLE_CLIENT_SECRET=
SETTINGS
  chmod 600 "$CONFIG"  # it can hold secrets
  [ -z "$DOMAIN" ] || change_setting CHEESECAKE_DOMAIN "$DOMAIN"
  [ "$PORTAL" = keep ] || change_setting CHEESECAKE_PORTAL "$PORTAL"
  if [ -n "$(setting CHEESECAKE_PORTAL)" ] && [ -z "$(setting CHEESECAKE_DOMAIN)" ]; then
    change_setting CHEESECAKE_PORTAL ""
    echo "The portal needs a domain, so it stays off. Give your domain before --portal."
  fi
  if ! grep -q '^CHEESECAKE_WEB=' "$CONFIG"; then
    change_setting CHEESECAKE_WEB "$BASE/current/web"
  fi
}

setting() { sed -n "s/^$1=//p" "$CONFIG" | tail -1; }
change_setting() {
  sed -i "/^$1=/d" "$CONFIG"
  echo "$1=$2" >> "$CONFIG"
}

write_service() {
  cat > "$UNIT" <<SERVICE
[Unit]
Description=Cheesecake deployment platform
After=network-online.target docker.service
Wants=network-online.target docker.service

[Service]
EnvironmentFile=$CONFIG
Environment=PYTHONUNBUFFERED=1 HOME=$DATA
ExecStart=$BASE/current/venv/bin/python -m cheesecake serve
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
SERVICE
  # For the admin of this machine: sudo cheesecake adduser NAME, or reset-two-step NAME
  cat > /usr/local/bin/cheesecake <<COMMAND
#!/bin/bash
[ "\$(id -u)" = 0 ] || { echo "Run this with sudo."; exit 1; }
set -a; . $CONFIG; set +a
exec $BASE/current/venv/bin/python -m cheesecake "\$@"
COMMAND
  chmod 755 /usr/local/bin/cheesecake
}

is_answering() {
  python3 - "$(setting CHEESECAKE_BIND)" "$(setting CHEESECAKE_PORT)" <<'PYTHON'
import sys, time, urllib.request
host, port = sys.argv[1].replace("0.0.0.0", "127.0.0.1"), sys.argv[2]
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
for _ in range(30):
    try:
        with opener.open(f"http://{host}:{port}/api/config", timeout=5) as answer:
            sys.exit(b'"version"' not in answer.read())
    except OSError:
        time.sleep(1)
sys.exit(1)
PYTHON
}

start() {
  local previous
  previous=$(readlink "$BASE/current" 2>/dev/null || true)
  ln -sfn "$RELEASE" "$BASE/current"
  if ! cheesecake has-users; then
    read -rp "Choose an admin username: " admin </dev/tty
    cheesecake adduser "$admin" --admin </dev/tty
  fi
  # The proxy container is made again, because its settings may have moved.
  docker rm -f cheesecake-proxy >/dev/null 2>&1 || true
  systemctl daemon-reload
  systemctl enable cheesecake 2>/dev/null
  systemctl restart cheesecake
  if is_answering; then
    [ -z "${FROM_VERSION_1:-}" ] || touch "$BASE/carried-over"
    return 0
  fi

  journalctl -u cheesecake -n 30 --no-pager || true
  if [ -n "${FROM_VERSION_1:-}" ]; then
    systemctl disable --now cheesecake 2>/dev/null || true
    rm -rf "$CONFIG" "$DATA"
    systemctl enable --now labd
    fail "The new version did not start, so version 1 runs again. The lines above say why."
  elif [ -n "$previous" ]; then
    ln -sfn "$previous" "$BASE/current"
    systemctl restart cheesecake
    fail "The new version did not start, so the previous one runs again. The lines above say why."
  fi
  fail "Cheesecake did not start. The lines above say why."
}

remove_old_releases() {
  # Keep the one that runs and the one before it.
  find "$BASE/releases" -mindepth 1 -maxdepth 1 -type d | sort | head -n -2 | xargs -r rm -rf
}

say_goodbye() {
  local ip domain portal
  ip=$(hostname -I | awk '{print $1}')
  domain=$(setting CHEESECAKE_DOMAIN) portal=$(setting CHEESECAKE_PORTAL)
  echo
  echo "Cheesecake is running. Open the dashboard and sign in:"
  [ -z "$portal" ] || echo "  https://$portal.$domain   from anywhere"
  echo "  http://$ip:$(setting CHEESECAKE_PORT)   on your home network"
  echo "Signing in takes two steps: have a phone with an authenticator app ready the first time."
  echo "It shows how to install the ch command on your computers."
  if [ -n "$domain" ]; then
    local proxy_port
    proxy_port=$(setting CHEESECAKE_PROXY_PORT)
    echo
    echo "Public addresses: https://APP.$domain"
    echo "  In your Cloudflare tunnel, send *.$domain to http://localhost:${proxy_port:-7080}"
  fi
  if [ -n "${FROM_VERSION_1:-}" ]; then
    echo
    echo "Version 1 is switched off and no longer needed. Once everything looks right, remove it with:"
    echo "  sudo rm -rf /opt/labd /var/lib/labd /etc/labd.env /etc/systemd/system/labd.service"
  fi
}

main() {
  parse_arguments "$@"
  check_machine
  unpack_release
  carry_over_version_1
  write_settings
  write_service
  start
  remove_old_releases
  say_goodbye
}

