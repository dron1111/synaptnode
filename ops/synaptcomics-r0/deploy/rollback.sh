#!/bin/bash
set -euo pipefail
# Only this deployment's exact include is removed, preserving unrelated concurrent edits.
config=$(readlink -f /etc/nginx/sites-enabled/synaptnode.com)
python3 - "$config" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
line='    include /etc/nginx/snippets/synaptcomics-r0.conf;\n'
assert s.count(line)<=1
if line in s: p.write_text(s.replace(line,'',1))
PY
nginx -t
systemctl reload nginx
systemctl disable --now synaptcomics-r0.service || true
echo ROLLED_BACK
