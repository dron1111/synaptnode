#!/bin/bash
set -euo pipefail
umask 077
app=/opt/synaptcomics-r0
test -x "$app/venv/bin/python"
test ! -e /etc/systemd/system/synaptcomics-r0.service
test ! -e /etc/nginx/snippets/synaptcomics-r0.conf
test ! -e /etc/synaptcomics-r0
test ! -e /var/lib/synaptcomics-r0
test ! -e /var/backups/synaptcomics-r0
test -f "$app/pilot.py"
test -f "$app/tavern.webp"
if getent passwd synaptcomics >/dev/null; then echo 'Service user already exists; stop for review'; exit 1; fi
if ss -ltn | grep -qE ':8097[[:space:]]'; then echo 'Port already occupied'; exit 1; fi
(cd "$app" && "$app/venv/bin/python" -m unittest -q)
useradd --system --no-create-home --shell /usr/sbin/nologin synaptcomics
install -d -o synaptcomics -g synaptcomics -m 0700 /var/lib/synaptcomics-r0
install -d -o root -g synaptcomics -m 0750 /etc/synaptcomics-r0
# Initialize once with private root-owned key and service-owned DB.
"$app/venv/bin/python" "$app/pilot.py" --db /var/lib/synaptcomics-r0/comics.sqlite --key /etc/synaptcomics-r0/image.key init
chown root:synaptcomics /etc/synaptcomics-r0/image.key
chmod 0640 /etc/synaptcomics-r0/image.key
chown synaptcomics:synaptcomics /var/lib/synaptcomics-r0/comics.sqlite
# Root curator loads the reference. Never place the original in the webroot.
"$app/venv/bin/python" "$app/pilot.py" --db /var/lib/synaptcomics-r0/comics.sqlite --key /etc/synaptcomics-r0/image.key reference "$app/tavern.webp" 'The Unfinished Evening — tavern reference' --caption 'Shared fictional tavern at the edge of the stars; Pixel the little dragon, the rainbow umbrella and the mysterious ceiling mark. Choose your own appearance and continuation. Ray and Pixel are fictional characters; do not assume any real person is depicted.'
rm -- "$app/tavern.webp"
install -m 0644 "$app/deploy/synaptcomics-r0.service" /etc/systemd/system/synaptcomics-r0.service
systemctl daemon-reload
systemctl start synaptcomics-r0.service
for i in 1 2 3 4 5; do
  if curl --fail --silent --show-error --max-time 3 http://127.0.0.1:8097/api/comics/v1/info >/dev/null; then break; fi
  sleep 1
done
curl --fail --silent --show-error --max-time 3 http://127.0.0.1:8097/api/comics/v1/info >/dev/null
test "$(curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:8097/api/comics/v1/references)" = 401
echo LOCAL_SERVICE_READY

# Change only the primary HTTPS server by including a dedicated snippet.
config=$(readlink -f /etc/nginx/sites-enabled/synaptnode.com)
test -f "$config"
install -d -m 0700 /var/backups/synaptcomics-r0
cp -a "$config" /var/backups/synaptcomics-r0/synaptnode.conf.before
install -m 0644 "$app/deploy/synaptcomics-r0.conf" /etc/nginx/snippets/synaptcomics-r0.conf
python3 - "$config" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
needle='    server_name synaptnode.com;\n'
assert s.count(needle)==1 and 'synaptcomics-r0.conf' not in s
p.write_text(s.replace(needle,needle+'    include /etc/nginx/snippets/synaptcomics-r0.conf;\n',1))
PY
if ! nginx -t; then
  cp -a /var/backups/synaptcomics-r0/synaptnode.conf.before "$config"
  rm /etc/nginx/snippets/synaptcomics-r0.conf
  systemctl stop synaptcomics-r0.service
  exit 1
fi
if ! systemctl reload nginx; then
  cp -a /var/backups/synaptcomics-r0/synaptnode.conf.before "$config"
  rm /etc/nginx/snippets/synaptcomics-r0.conf
  nginx -t && systemctl reload nginx
  systemctl stop synaptcomics-r0.service
  exit 1
fi
echo HTTPS_ROUTE_STAGED
