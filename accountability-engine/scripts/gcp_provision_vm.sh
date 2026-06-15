#!/usr/bin/env bash
# gcp_provision_vm.sh
#
# Run this ONCE from your local machine (with gcloud CLI authenticated).
# It creates the Compute Engine VM, static IP, and firewall rules.
#
# Prerequisites (local machine):
#   gcloud auth login
#   gcloud config set project YOUR_PROJECT_ID
#
# Usage:
#   chmod +x scripts/gcp_provision_vm.sh
#   PROJECT=your-gcp-project ZONE=us-west1-a bash scripts/gcp_provision_vm.sh

set -euo pipefail

PROJECT="${PROJECT:?Set PROJECT=your-gcp-project-id}"
ZONE="${ZONE:-us-west1-a}"
REGION="${ZONE%-*}"          # strip the last -x to get region
INSTANCE="accountability-engine"
MACHINE="e2-standard-2"
DISK_GB=40
IMAGE_FAMILY="ubuntu-2204-lts"
IMAGE_PROJECT="ubuntu-os-cloud"
STATIC_IP_NAME="accountability-engine-ip"
FIREWALL_TAG="accountability-engine"

echo "==> [1/5] Reserving static external IP"
gcloud compute addresses create "${STATIC_IP_NAME}" \
  --project="${PROJECT}" \
  --region="${REGION}" \
  --network-tier=STANDARD 2>/dev/null || echo "  (address already exists, continuing)"

STATIC_IP=$(gcloud compute addresses describe "${STATIC_IP_NAME}" \
  --project="${PROJECT}" \
  --region="${REGION}" \
  --format="value(address)")
echo "  Static IP: ${STATIC_IP}"

echo "==> [2/5] Creating firewall rule (HTTP/HTTPS + SSH from IAP)"
gcloud compute firewall-rules create "allow-http-https-${FIREWALL_TAG}" \
  --project="${PROJECT}" \
  --allow=tcp:80,tcp:443,udp:443 \
  --target-tags="${FIREWALL_TAG}" \
  --source-ranges=0.0.0.0/0 \
  --description="HTTP/HTTPS for Caddy on accountability-engine VM" 2>/dev/null \
  || echo "  (rule already exists, continuing)"

# SSH via IAP only — no public port 22 in INGRESS from 0.0.0.0/0
gcloud compute firewall-rules create "allow-ssh-iap-${FIREWALL_TAG}" \
  --project="${PROJECT}" \
  --allow=tcp:22 \
  --target-tags="${FIREWALL_TAG}" \
  --source-ranges=35.235.240.0/20 \
  --description="SSH via Identity-Aware Proxy" 2>/dev/null \
  || echo "  (IAP SSH rule already exists, continuing)"

echo "==> [3/5] Creating VM (${MACHINE}, ${DISK_GB}GB, ${ZONE})"
gcloud compute instances create "${INSTANCE}" \
  --project="${PROJECT}" \
  --zone="${ZONE}" \
  --machine-type="${MACHINE}" \
  --image-family="${IMAGE_FAMILY}" \
  --image-project="${IMAGE_PROJECT}" \
  --boot-disk-size="${DISK_GB}GB" \
  --boot-disk-type=pd-balanced \
  --network-tier=STANDARD \
  --address="${STATIC_IP_NAME}" \
  --region="${REGION}" \
  --tags="${FIREWALL_TAG}" \
  --metadata=enable-oslogin=TRUE 2>/dev/null \
  || echo "  (instance already exists, continuing)"

echo "==> [4/5] Installing Docker + Compose on the VM via SSH"
# Uses gcloud IAP tunnel — no public SSH port needed
gcloud compute ssh "${INSTANCE}" --zone="${ZONE}" --project="${PROJECT}" \
  --tunnel-through-iap --command "
set -euo pipefail
if ! command -v docker &>/dev/null; then
  sudo apt-get update -qq
  sudo apt-get install -y -qq ca-certificates curl gnupg lsb-release
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
    | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  echo \"deb [arch=\$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
    https://download.docker.com/linux/ubuntu \$(lsb_release -cs) stable\" \
    | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
  sudo apt-get update -qq
  sudo apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  sudo usermod -aG docker \$USER
  echo 'Docker installed.'
else
  echo 'Docker already present.'
fi
"

echo "==> [5/5] Done"
echo ""
echo "Static IP: ${STATIC_IP}"
echo ""
echo "Next steps:"
echo "  1. Point your domain DNS A record -> ${STATIC_IP}"
echo "     OR use ${STATIC_IP}.nip.io as your DOMAIN (no DNS setup needed)."
echo "  2. Run:  bash scripts/gcp_deploy.sh"
