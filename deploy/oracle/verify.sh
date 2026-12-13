#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# After a deploy: check the live site end to end, from the outside, over HTTPS.
#   cd ~/Pranix/deploy/oracle && ./verify.sh            (Oracle: reads PRANIX_DOMAIN from .env)
#   ./verify.sh pranix.duckdns.org                      (or name it)
#   deploy/oracle/verify.sh pranix.onrender.com         (Render, D89: same checks from any machine)
# Uses only the invented sample chart (8 Dec 1984, 00:20, Pune). Prints PASS/FAIL per check; exits 1 on any FAIL.
set -uo pipefail
cd "$(dirname "$0")"
DOMAIN="${1:-$(grep -E '^PRANIX_DOMAIN=' .env 2>/dev/null | cut -d= -f2- | tr -d '[:space:]')}"
[ -n "$DOMAIN" ] || { echo "usage: ./verify.sh <domain> (or set PRANIX_DOMAIN in .env)"; exit 2; }
B="${VERIFY_BASE:-https://$DOMAIN}"   # VERIFY_BASE: only to test this script against a local server
local_test=$([ -n "${VERIFY_BASE:-}" ] && echo 1 || true)
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0

ok()   { if "$@" >/dev/null 2>&1; then printf 'PASS  %s\n' "$LABEL"; else printf 'FAIL  %s\n' "$LABEL"; fails=$((fails + 1)); fi; }
is()   { [ "$1" = "$2" ]; }
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
# python3 on Linux and macOS; on Windows (Git Bash) "python3" is often only a Microsoft Store stub, so
# use whichever actually runs
PY=python3; "$PY" -c "" 2>/dev/null || PY=python
"$PY" -c "" 2>/dev/null || { echo "verify.sh needs Python 3 (python3 or python on PATH)"; exit 2; }
py()   { "$PY" - "$@"; }                       # py FILE <<'EOF' ... EOF: the JSON file is sys.argv[1]
spa=(-H "X-Requested-With: pranix-spa")

echo "Checking $B"
LABEL="HTTPS answers (/healthz)";                               ok curl -fsS "$B/healthz"
LABEL="Ready: golden self-test and place data (/readyz)";       ok grep -q ready <(curl -fsS "$B/readyz")
[ -z "$local_test" ] && { LABEL="HTTP redirects to HTTPS";        ok grep -qE '^30[178]$' <(code "http://$DOMAIN/"); }

curl -fsS "$B/version" > "$T/v.json" || echo '{}' > "$T/v.json"
LABEL="Production mode: the developer view is off (D88)"
ok py "$T/v.json" <<'EOF'
import json, sys; assert json.load(open(sys.argv[1]))["feature_flags"]["chat_debug"] is False
EOF
LABEL="Swiss Ephemeris files in use, not the Moshier fallback (D79)"
ok py "$T/v.json" <<'EOF'
import json, sys; assert json.load(open(sys.argv[1]))["ephemeris_mode"] == "swieph"
EOF
py "$T/v.json" <<'EOF' || true
import json, sys; d = json.load(open(sys.argv[1])); print("      flags:", d.get("feature_flags"), " AI:", d.get("ai_providers"))
EOF
flag() { py "$T/v.json" "$1" <<'EOF'
import json, sys; sys.exit(0 if json.load(open(sys.argv[1]))["feature_flags"].get(sys.argv[2]) else 1)
EOF
}

LABEL="No API map in production (/openapi.json is 404, D86)";   ok is "$(code "$B/openapi.json")" 404
curl -fsS -D "$T/h.txt" -o /dev/null "$B/"   # GET, not HEAD: the app answers HEAD on / with 405
[ -z "$local_test" ] && { LABEL="Security header: HSTS"; ok grep -qi '^strict-transport-security' "$T/h.txt"; }
LABEL="Security header: Content-Security-Policy";               ok grep -qi '^content-security-policy' "$T/h.txt"
[ -z "$local_test" ] && { LABEL="Server software not announced"; ok bash -c "! grep -qiE '^(server|x-render-origin-server):.*(uvicorn|python|caddy)' '$T/h.txt'"; }
LABEL="Cross-site writes refused without the app's header (CSRF, D85)"
ok is "$(code -X POST "$B/v1/profiles" -H 'content-type: application/json' -d '{}')" 403

curl -fsS "$B/v1/places?q=pune" > "$T/places.json" || echo '[]' > "$T/places.json"
LABEL="Place search: Pune in Asia/Kolkata"
ok py "$T/places.json" <<'EOF'
import json, sys; assert json.load(open(sys.argv[1]))[0]["tz"] == "Asia/Kolkata"
EOF

curl -fsS -X POST "$B/v1/profiles" -H "content-type: application/json" -H "X-Age-Confirmed: true" "${spa[@]}" \
  -d '{"place":{"lat":18.5204,"lon":73.8567},"local_datetime":"1984-12-08T00:20:00","birth_time_known":true}' \
  > "$T/p.json" || echo '{}' > "$T/p.json"
LABEL="Sample chart: Leo rising"
ok py "$T/p.json" <<'EOF'
import json, sys; assert json.load(open(sys.argv[1]))["master"]["d1"]["lagna"]["sign"] == "Leo"
EOF
pid=$(py "$T/p.json" <<'EOF' 2>/dev/null
import json, sys; print(json.load(open(sys.argv[1]))["profile_id"])
EOF
)
if [ -n "$pid" ]; then
  start=$(date +%s)
  curl -fsSN --max-time 120 "$B/v1/profiles/$pid/insights" > "$T/sse.txt"
  LABEL="All twelve cards stream end to end ($(( $(date +%s) - start ))s)"
  ok is "$(grep -c '^event: insight' "$T/sse.txt")" 12
  curl -fsS "$B/v1/profiles/$pid/dasha" > "$T/dasha.json" || echo '[]' > "$T/dasha.json"
  LABEL="Dasha timeline"
  ok py "$T/dasha.json" <<'EOF'
import json, sys; assert len(json.load(open(sys.argv[1]))) == 9
EOF
  LABEL="Card image renders (fonts and Cairo in the image)"
  ok is "$(curl -s -o /dev/null -w '%{content_type}' "$B/v1/profiles/$pid/cards/birthstar.png")" image/png
  if flag inspect; then
    curl -fsS "$B/v1/profiles/$pid/inspect/d1" > "$T/i.json" || echo '{}' > "$T/i.json"
    LABEL="Chart Inspector"
    ok py "$T/i.json" <<'EOF'
import json, sys; assert len(json.load(open(sys.argv[1]))["bundles"]) == 21
EOF
  fi
  if flag chat; then
    curl -fsSN --max-time 120 -X POST "$B/v1/chat" -H 'content-type: application/json' "${spa[@]}" \
      -d "{\"chart_ref\":\"$pid\",\"message\":\"What stands out in my chart?\"}" > "$T/chat.txt"
    LABEL="VEDA answers end to end";                            ok grep -q '^event: done' "$T/chat.txt"
  else
    LABEL="VEDA is off (404) until its go-live gates pass"
    ok is "$(code -X POST "$B/v1/chat" -H 'content-type: application/json' "${spa[@]}" -d "{\"chart_ref\":\"$pid\",\"message\":\"hi\"}")" 404
  fi
else
  printf 'FAIL  %s\n' "Could not make the sample chart; skipping the chart checks"; fails=$((fails + 1))
fi

echo
if [ "$fails" -eq 0 ]; then echo "All checks passed."; else echo "$fails check(s) failed. See README 'Troubleshooting'."; exit 1; fi
