#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
base="$HOME/.local/share/derivative-job-alert"
test -f "$base/instant.py"
"$base/.venv/bin/python" -m pip install --only-binary=:all: "XlsxWriter>=3.2,<4"
"$base/.venv/bin/python" -m unittest > /dev/null
for f in fields.py listings.py instant.py assistant_bot.py ifsc_groups.py registry.py cities.py companies.py discovery.py job_alert.py; do
  install -m 600 "$f" "$base/$f.new"
  mv "$base/$f.new" "$base/$f"
done
systemctl --user restart derivative-job-alert.service
sleep 2
systemctl --user is-active derivative-job-alert.service
