#!/usr/bin/env bash
# Run only against the fresh disposable Compose project created below.
set -euo pipefail
cd "$(dirname "$0")/.."
export BUILD_VERSION="ci-${GITHUB_RUN_ID:-$$}"
export ADMIN_EMAIL="smoke@example.com"
export ADMIN_PASSWORD="$(openssl rand -hex 24)"
export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
export MFA_KEY="$(openssl rand -base64 32 | tr '+/' '-_')"
compose_smoke() { docker compose -p "st-check-$$" --env-file profiles/testing "$@"; }
trap 'compose_smoke down --volumes' EXIT
compose_smoke config --quiet
compose_smoke build api web
compose_smoke up -d --no-build --wait --wait-timeout 180
compose_smoke exec -T worker python -m app.workers.maintenance
compose_smoke exec -T worker python -m app.workers.health
python - <<'PY'
import json,os,urllib.request,http.cookiejar
base="http://127.0.0.1:3192"
opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
assert opener.open(base).status==200
assert json.load(opener.open(base+"/api/health"))["worker"]
auth=urllib.request.Request(base+"/api/auth/login",json.dumps(dict(email=os.environ["ADMIN_EMAIL"],password=os.environ["ADMIN_PASSWORD"])).encode(),{"Content-Type":"application/json"})
with opener.open(auth) as r: assert "HttpOnly" in r.headers["Set-Cookie"]
assert len(json.load(opener.open(base+"/api/sites")))==1
assert json.load(opener.open(base+"/api/system/info"))["last_backup"]
PY
compose_smoke restart api worker
compose_smoke up -d --wait --wait-timeout 180 --no-build
curl --retry 8 --retry-all-errors -fsS http://127.0.0.1:3192/api/health | grep '"database":1'
