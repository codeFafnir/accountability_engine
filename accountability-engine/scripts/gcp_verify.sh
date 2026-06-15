#!/usr/bin/env bash
# gcp_verify.sh
#
# Run on the VM after gcp_deploy.sh to confirm all services are healthy
# and persistence volumes are properly mounted.
#
# Usage (from the VM):
#   bash /opt/accountability-engine/scripts/gcp_verify.sh

set -euo pipefail

DEPLOY_DIR="/opt/accountability-engine"
cd "${DEPLOY_DIR}"

COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml"

echo "==> Service status"
${COMPOSE} ps

echo ""
echo "==> API health"
curl -sf http://localhost:8000/api/v1/health && echo " OK" || echo " FAILED — check: ${COMPOSE} logs api"

echo ""
echo "==> API key sanity (replace API_KEY_HERE with your key)"
API_KEY=$(grep '^API_KEY=' .env | cut -d= -f2- | tr -d '"')
STATUS=$(curl -s -o /dev/null -w "%{http_code}" -H "X-API-Key: ${API_KEY}" http://localhost:8000/api/v1/meetings)
if [[ "${STATUS}" == "200" ]]; then
  echo "  /meetings -> 200 OK"
else
  echo "  /meetings -> HTTP ${STATUS} (expected 200) — check credentials"
fi

echo ""
echo "==> LEANN index dir"
ls -lh /opt/accountability-engine/data/leann/ 2>/dev/null \
  || echo "  (empty — indexes will be built on first ingest)"

echo ""
echo "==> Uploads dir"
ls -lh /opt/accountability-engine/data/uploads/ 2>/dev/null \
  || echo "  (empty — VTT files will appear after first ingest)"

echo ""
echo "==> Postgres data volume"
${COMPOSE} exec -T postgres psql -U accountability -c "\dt" accountability 2>/dev/null \
  && echo "  DB tables present" \
  || echo "  Run: ${COMPOSE} exec api alembic upgrade head"

echo ""
echo "==> Caddy TLS / frontend"
DOMAIN=$(grep '^DOMAIN=' .env | cut -d= -f2- | tr -d '"')
HTTP_STATUS=$(curl -sk -o /dev/null -w "%{http_code}" "https://${DOMAIN}/" 2>/dev/null || echo "0")
if [[ "${HTTP_STATUS}" == "200" ]]; then
  echo "  https://${DOMAIN}/ -> 200 OK"
elif [[ "${HTTP_STATUS}" == "0" ]]; then
  echo "  Could not reach https://${DOMAIN}/ (DNS not yet propagated or TLS pending?)"
else
  echo "  https://${DOMAIN}/ -> HTTP ${HTTP_STATUS}"
fi

echo ""
echo "==> Discord bot health"
DISCORD_STATUS=$(curl -s -H "X-API-Key: ${API_KEY}" http://localhost:8000/api/v1/health/discord 2>/dev/null || echo "{}")
CONNECTED=$(echo "${DISCORD_STATUS}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('connected','false'))" 2>/dev/null || echo "false")
REASON=$(echo "${DISCORD_STATUS}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('reason') or '')" 2>/dev/null || echo "")
if [[ "${CONNECTED}" == "True" ]]; then
  BOT_USER=$(echo "${DISCORD_STATUS}" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('bot_user') or '')" 2>/dev/null || echo "")
  echo "  Discord bot: CONNECTED (${BOT_USER})"
else
  echo "  Discord bot: NOT CONNECTED — reason: ${REASON:-unknown}"
  echo "  Tip: check Settings page in the UI for a fix hint, or run: ${COMPOSE} logs discord-bot"
fi

echo ""
echo "==> Done"
