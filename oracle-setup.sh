#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
umask 077
if [[ $(id -u) == 0 ]]; then echo 'Use your normal SSH user, without sudo.'; exit 1; fi
free -m
df -h .
py=""
for candidate in python3.12 python3.11 python3.10 python3; do
  if "$candidate" -c 'import venv,sys; assert sys.version_info >= (3,10)' 2>/dev/null; then
    py=$candidate
    break
  fi
done
if [[ -z $py ]]; then echo 'Python 3.10+ with venv needed'; exit 1; fi
"$py" --version
systemctl --user show-environment >/dev/null
if [[ ${1:-} == --check ]]; then exit 0; fi
case ${1:-} in --install|--resume) ;; *) echo "Use --check, --resume or --install"; exit 1;; esac
if ! awk '/MemAvailable/ {exit ($2 < 307200)}' /proc/meminfo; then
  echo 'Less than 300 MiB available. Review memory usage first.'
  exit 1
fi
base="$HOME/.local/share/derivative-job-alert"
unit="$HOME/.config/systemd/user/derivative-job-alert.service"
if [[ -e $unit || -e $base/.env ]]; then
  echo 'Existing service or credentials found. Stopping.'
  exit 1
fi
if [[ $1 == --resume ]]; then
  cd "$base"
  [[ -x .venv/bin/python && -f instant.py ]] || { echo 'Incomplete environment'; exit 1; }
  .venv/bin/python -m unittest > /dev/null
else
  [[ ! -e $base ]] || { echo 'Try --resume after interrupted setup.'; exit 1; }
  mkdir -p "$(dirname "$unit")" "$(dirname "$base")"
  mkdir "$base"
  cp fields.py assistant_bot.py ifsc_groups.py registry.py cities.py companies.py discovery.py instant.py job_alert.py listings.py requirements.txt test_job_alert.py "$base/"
  cd "$base"
  "$py" -m venv .venv
  .venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
  .venv/bin/python -m unittest > /dev/null
fi
while true; do
  read -rsp 'Derivative Job Alert token (hidden): ' token
  echo
  [[ $token =~ ^[0-9]+:[a-zA-Z0-9_-]+$ ]] && break
  echo 'Invalid token format. Paste only the BotFather token.'
done
while true; do
  read -rp 'Private Telegram chat ID: ' chat
  [[ $chat =~ ^[1-9][0-9]*$ ]] && break
  echo 'Enter digits only. Please try again.'
done
printf 'BOT_TOKEN=%s\nCHAT_ID=%s\n' "$token" "$chat" > .env
unset token chat
cat > "$unit" <<'UNIT'
[Unit]
Description=Derivative Job Alert listener
[Service]
WorkingDirectory=%h/.local/share/derivative-job-alert
ExecStart=%h/.local/share/derivative-job-alert/.venv/bin/python -u instant.py
Restart=on-failure
RestartSec=15
MemoryMax=256M
CPUQuota=40%
Nice=10
NoNewPrivileges=true
UMask=0077
[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
echo 'Setup complete. Enable linger and switch GitHub polling before starting the service.'
