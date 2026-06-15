#!/usr/bin/env bash
# gcp_deploy.sh
#
# Deploys / re-deploys the accountability engine on the GCP Compute Engine VM.
# Run from your local machine after gcp_provision_vm.sh completes.
#
# Usage:
#   PROJECT=your-gcp-project \
#   ZONE=us-west1-a \
#   DOMAIN=myapp.example.com \
#     bash scripts/gcp_deploy.sh
#
# The script:
#   1. rsync the repo to the VM (secrets NOT included — .env must exist on VM)
#   2. SSH onto the VM and run docker compose up --build

set -euo pipefail

PROJECT="${PROJECT:?Set PROJECT=your-gcp-project-id}"
ZONE="${ZONE:-us-west1-a}"
DOMAIN="${DOMAIN:?Set DOMAIN=your domain or <ip>.nip.io}"
INSTANCE="accountability-engine"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> Syncing repo to VM (skipping .env, data/, uploads/, .git/)"
gcloud compute scp --recurse \
  --tunnel-through-iap \
  --project="${PROJECT}" \
  --zone="${ZONE}" \
  "${REPO_ROOT}/." \
  "${INSTANCE}:/opt/accountability-engine" \
  --scp-flag="-o StrictHostKeyChecking=no" \
  -- \
  --exclude=".env" \
  --exclude="*.env" \
  --exclude="data/" \
  --exclude="backend/data/" \
  --exclude=".git/" \
  --exclude="__pycache__/" \
  --exclude="*.pyc" \
  --exclude="node_modules/" \
  2>/dev/null || {
    # gcloud scp doesn't support --exclude; fall back to rsync via IAP tunnel
    REMOTE_USER=$(gcloud compute ssh "${INSTANCE}" --zone="${ZONE}" --project="${PROJECT}" \
      --tunnel-through-iap --command "echo \$USER" 2>/dev/null | tr -d '\r')
    gcloud compute start-iap-tunnel "${INSTANCE}" 22 \
      --local-host-port=localhost:2222 \
      --zone="${ZONE}" \
      --project="${PROJECT}" &
    IAP_PID=$!
    sleep 3
    rsync -az --delete \
      --exclude=".env" \
      --exclude="*.env" \
      --exclude="data/" \
      --exclude="backend/data/" \
      --exclude=".git/" \
      --exclude="__pycache__/" \
      --exclude="*.pyc" \
      --exclude="node_modules/" \
      -e "ssh -p 2222 -o StrictHostKeyChecking=no" \
      "${REPO_ROOT}/" \
      "${REMOTE_USER}@localhost:/opt/accountability-engine/"
    kill "${IAP_PID}" 2>/dev/null || true
  }

echo "==> Building and starting services on VM"
gcloud compute ssh "${INSTANCE}" --zone="${ZONE}" --project="${PROJECT}" \
  --tunnel-through-iap --command "
set -euo pipefail
cd /opt/accountability-engine

# Verify .env exists (must be placed on VM manually — never synced from local)
if [[ ! -f .env ]]; then
  echo 'ERROR: /opt/accountability-engine/.env not found.'
  echo 'Create it on the VM first. See DEPLOY.md -> GCP section.'
  exit 1
fi

# Inject DOMAIN into env for Caddy (non-secret, derived from deployment param)
grep -q '^DOMAIN=' .env && sed -i \"s|^DOMAIN=.*|DOMAIN=${DOMAIN}|\" .env \
  || echo 'DOMAIN=${DOMAIN}' >> .env

# BuildKit required for the multi-stage frontend build
export DOCKER_BUILDKIT=1

# Pull base images first to avoid rate-limit on build
docker compose -f docker-compose.yml -f docker-compose.prod.yml pull postgres redis caddy 2>/dev/null || true

# Build backend image once (shared by api / worker / beat / discord-bot)
docker compose -f docker-compose.yml -f docker-compose.prod.yml build --build-arg BUILDKIT_INLINE_CACHE=1 api

# Build frontend static assets into the named volume
VITE_API_KEY=\$(grep '^API_KEY=' .env | cut -d= -f2-)
docker compose -f docker-compose.yml -f docker-compose.prod.yml build \
  --build-arg VITE_API_KEY=\"\${VITE_API_KEY}\" frontend

# Start / restart everything
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d

echo 'Waiting for API health check...'
for i in \$(seq 1 30); do
  if curl -sf http://localhost:8000/api/v1/health > /dev/null 2>&1; then
    echo \"  API healthy after \${i}s\"
    break
  fi
  sleep 2
done

echo ''
echo 'Services running:'
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
"

echo ""
echo "==> Deployment complete"
echo "    Dashboard: https://${DOMAIN}"
echo "    API health: https://${DOMAIN}/api/v1/health"
