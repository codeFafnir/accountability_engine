#!/usr/bin/env bash
# gcp_setup_env.sh
#
# Run this ONCE on the VM to create /opt/accountability-engine/.env and
# /opt/accountability-engine/frontend/.env.
#
# Do NOT run this locally — it writes secrets to the VM only.
# SSH in first:
#   gcloud compute ssh accountability-engine --tunnel-through-iap \
#     --zone=us-west1-a --project=YOUR_PROJECT
# Then run:
#   bash /opt/accountability-engine/scripts/gcp_setup_env.sh

set -euo pipefail

DEPLOY_DIR="/opt/accountability-engine"
ENV_FILE="${DEPLOY_DIR}/.env"
FRONTEND_ENV="${DEPLOY_DIR}/frontend/.env"

if [[ -f "${ENV_FILE}" ]]; then
  echo "WARNING: ${ENV_FILE} already exists. Skipping to avoid overwriting secrets."
  echo "Edit it manually if needed."
  exit 0
fi

# ── Prompt for required secrets ────────────────────────────────────────────────
read -rp "API_KEY (any strong random string): " API_KEY
read -rp "GEMINI_API_KEY (Google AI Studio): " GEMINI_API_KEY
read -rp "DISCORD_BOT_TOKEN: " DISCORD_BOT_TOKEN
read -rp "DISCORD_GUILD_ID: " DISCORD_GUILD_ID
read -rp "DISCORD_COMMITMENTS_CHANNEL_ID: " DISCORD_COMMITMENTS_CHANNEL_ID
read -rp "DOMAIN (e.g. myapp.example.com or <ip>.nip.io): " DOMAIN
read -rp "GOOGLE_CLIENT_ID (leave blank to skip calendar): " GOOGLE_CLIENT_ID
read -rp "GOOGLE_CLIENT_SECRET (leave blank to skip calendar): " GOOGLE_CLIENT_SECRET

FRONTEND_URL="https://${DOMAIN}"
GOOGLE_REDIRECT_URI="${FRONTEND_URL}/api/v1/oauth/google/callback"

# ── Write .env ────────────────────────────────────────────────────────────────
cat > "${ENV_FILE}" <<EOF
API_KEY=${API_KEY}
DATABASE_URL=postgresql+psycopg2://accountability:accountability@postgres:5432/accountability
REDIS_URL=redis://redis:6379/0

GEMINI_API_KEY=${GEMINI_API_KEY}
GEMINI_MODEL=gemini-2.5-flash
GEMINI_MODEL_STAGE1=gemini-2.5-flash
GEMINI_MODEL_STAGE2=gemini-2.5-flash
GEMINI_MODEL_STAGE3=gemini-2.5-flash
GEMINI_MODEL_STAGE4=gemini-2.5-flash

DISCORD_BOT_TOKEN=${DISCORD_BOT_TOKEN}
DISCORD_GUILD_ID=${DISCORD_GUILD_ID}
DISCORD_COMMITMENTS_CHANNEL_ID=${DISCORD_COMMITMENTS_CHANNEL_ID}

GOOGLE_CLIENT_ID=${GOOGLE_CLIENT_ID}
GOOGLE_CLIENT_SECRET=${GOOGLE_CLIENT_SECRET}
GOOGLE_REDIRECT_URI=${GOOGLE_REDIRECT_URI}

LEANN_INDEX_DIR=/app/data/leann
LEANN_BACKEND=hnsw

WORKSPACE_TZ=America/Los_Angeles
UPLOAD_DIR=/app/data/uploads

FRONTEND_URL=${FRONTEND_URL}
CORS_EXTRA_ORIGINS=
DOMAIN=${DOMAIN}
EOF

chmod 600 "${ENV_FILE}"
echo "Wrote ${ENV_FILE}"

# ── Write frontend/.env ───────────────────────────────────────────────────────
mkdir -p "${DEPLOY_DIR}/frontend"
cat > "${FRONTEND_ENV}" <<EOF
VITE_API_KEY=${API_KEY}
EOF
chmod 600 "${FRONTEND_ENV}"
echo "Wrote ${FRONTEND_ENV}"

echo ""
echo "Next step: run  bash ${DEPLOY_DIR}/scripts/gcp_deploy.sh"
echo "(from your local machine, with PROJECT / ZONE / DOMAIN env vars set)"
