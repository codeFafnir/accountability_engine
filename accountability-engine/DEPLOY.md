# Meeting Accountability Engine — Deploy

## Prerequisites

- Docker and Docker Compose
- Google AI Studio API key (Gemini)
- Discord bot + server (follow-ups and renegotiation)
- Google OAuth client (optional for calendar)

## Quick start

```bash
cd accountability-engine
cp .env.example .env
# Edit .env with GEMINI_API_KEY, DISCORD_*, API_KEY, etc.

docker compose up --build
```

- API: http://localhost:8000/api/v1/health
- Frontend: http://localhost:5173
- Postgres: localhost:5433

Services: `api`, `worker`, `beat`, `discord-bot`, `frontend`

## Migrations

```bash
cd backend
alembic upgrade head
```

If upgrading from Slack schema: migration `002_discord` renames columns automatically.

## Seed demo data

```bash
cd backend
PYTHONPATH=. python scripts/seed_demo.py
```

Uses `tests/fixtures/sample.vtt` — no Discord or Google required (Gemini mock when `GEMINI_API_KEY` empty).

## API key

All protected routes require header: `X-API-Key: <API_KEY from .env>`

## Discord bot setup

1. Create an application at https://discord.com/developers/applications
2. Bot → **Reset Token** → set `DISCORD_BOT_TOKEN` in `.env`
3. Enable **Privileged Gateway Intents**: `SERVER MEMBERS INTENT`, `MESSAGE CONTENT INTENT`
4. OAuth2 → URL Generator → invite bot with scopes: `bot`, permissions: `Send Messages`, `Create Public Threads`, `Read Message History`
5. Create a channel e.g. `#commitments` → copy channel ID → `DISCORD_COMMITMENTS_CHANNEL_ID`
6. Copy server (guild) ID → `DISCORD_GUILD_ID` (Developer Mode → right-click server)

### How follow-ups work

- Daily Celery job posts a message in `#commitments` mentioning the owner (`@user`)
- Bot creates a **thread** on that message for renegotiation/disputes
- `discord-bot` service listens for replies in those threads

### Renegotiation / dispute in Discord

Reply in the follow-up thread:

- `"I need two more days"` → Stage 4 renegotiation
- `"I didn't agree to this"` → dispute flow (pauses follow-ups, surfaces citation)

## Google Calendar OAuth

1. Create OAuth client in Google Cloud Console
2. Add redirect URI: `http://localhost:8000/api/v1/oauth/google/callback`
3. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
4. Connect via Settings page in dashboard

## LEANN indexes

Persisted in `data/leann/` (Docker volume). Rebuild via `POST /api/v1/rag/reindex`.

## Run tests

```bash
cd backend
PYTHONPATH=. pytest tests/ -q
```

## End-to-end UI walkthrough

Use the demo meeting transcript designed to exercise every human-in-the-loop mode.

**File:** `fixtures/e2e_demo_meeting.vtt`

### Upload

1. Open **Ingest** → upload `fixtures/e2e_demo_meeting.vtt`
2. Title: `E2E Demo — Sprint Planning`
3. Click **Upload & extract** → **View meeting**

### What each part triggers

| Transcript moment | Speaker | Expected behavior | UI action |
|-------------------|---------|-------------------|-----------|
| API spec by May 23 | Jake Smith | Auto-resolved, open commitment | Graph + audit drawer |
| Ship dashboard | Priya Patel | Open + dependency on Jake | Graph edge |
| Vendor integration | Alex Chen | Auto-resolved (full name) | Green node |
| Security review | **Alex** (short) | `pending_identity` | Speaker Resolution Queue |
| Deployment checklist | Jake Smith | Second open commitment | Multiple nodes |
| Weekly metrics | **Jordan L.** | Ambiguous speaker | Manual confirm |
| Runbook Thursday | Priya Patel | Open commitment | RAG search |
| Budget / Guest / Phone | Blocked speakers | No Discord follow-ups | Blocked in speaker queue |
| Venting / maybe / I think | Various | **Not extracted** | Absent from graph |

### Mock Discord directory (no token required)

When `DISCORD_BOT_TOKEN` is empty:

- Jake Smith (`100001`)
- Priya Patel (`100002`)
- Alex Chen (`100003`) — full name only
- Jordan Lee (`100004`) — confirm manually for `Jordan L.`

---

## Deploy on Google Cloud (Compute Engine VM)

This is the recommended path for a shared / always-on demo.
All services run inside `docker compose` on a single Ubuntu VM, with Caddy
handling HTTPS and the frontend static build.

### Prerequisites (local machine)

- `gcloud` CLI installed and authenticated (`gcloud auth login`)
- `gcloud config set project YOUR_PROJECT_ID`
- Billing enabled on the project with your cloud credits

### Step 1 — Provision the VM

```bash
cd accountability-engine
PROJECT=your-gcp-project-id ZONE=us-west1-a bash scripts/gcp_provision_vm.sh
```

This creates:
- An `e2-standard-2` Ubuntu 22.04 VM (8 GB RAM, 40 GB disk)
- A reserved static external IP
- Firewall rules: port 80/443 public, SSH only via IAP (no public port 22)
- Docker Engine + Compose plugin installed on the VM

Note the static IP printed at the end.

### Step 2 — Set up DNS / domain

**Option A (no registrar needed for testing):**
Use `<static-ip>.nip.io` as your domain.
Caddy resolves TLS automatically — no DNS record needed.

**Option B (real domain):**
Add an `A` record pointing your domain to the static IP.

### Step 3 — Configure secrets on the VM

SSH into the VM and run the interactive setup script:

```bash
gcloud compute ssh accountability-engine --tunnel-through-iap \
  --zone=us-west1-a --project=YOUR_PROJECT
# once on the VM:
bash /opt/accountability-engine/scripts/gcp_setup_env.sh
```

You will be prompted for:
- `API_KEY` — any strong random string
- `GEMINI_API_KEY` — from Google AI Studio
- `DISCORD_BOT_TOKEN`, `DISCORD_GUILD_ID`, `DISCORD_COMMITMENTS_CHANNEL_ID`
- `DOMAIN` — your domain or `<ip>.nip.io`
- `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` (optional, for calendar)

The script writes `/opt/accountability-engine/.env` (mode 600) and
`/opt/accountability-engine/frontend/.env`. These files **never** leave the VM.

Update your Google OAuth app in Cloud Console:
- Add authorized redirect URI: `https://<DOMAIN>/api/v1/oauth/google/callback`

### Step 4 — Deploy

```bash
# From your local machine:
PROJECT=your-gcp-project-id ZONE=us-west1-a DOMAIN=myapp.example.com \
  bash scripts/gcp_deploy.sh
```

This rsync-es the repo (excluding secrets/data), builds the Docker images on
the VM, and starts all services with `docker-compose.prod.yml`.

### Step 5 — Verify

On the VM:

```bash
bash /opt/accountability-engine/scripts/gcp_verify.sh
```

Dashboard should be live at `https://<DOMAIN>`.
API health: `https://<DOMAIN>/api/v1/health`.
Discord bot status: open the dashboard → **Settings** page and check the **Discord Bot** card. It shows green when the bot is connected and the Message Content intent is active, or a red badge with a one-line fix hint if something is misconfigured.

### Privacy hardening (review feedback)

The prod setup includes:
- **HTTPS only** — Caddy auto-TLS; HSTS header enforced
- **No public DB or Redis ports** — `docker-compose.prod.yml` removes host port bindings
- **SSH via IAP only** — no public port 22; access via `gcloud compute ssh --tunnel-through-iap`
- **Secrets on VM only** — `.env` is never committed (already in `.gitignore`)
- **Optional basic-auth** — uncomment the `basicauth` block in `Caddyfile` and set
  `CADDY_USER` / `CADDY_HASH` in `.env` to add a login gate in front of the dashboard

Use a **private Discord channel** for `#commitments` (transcripts contain sensitive meeting content).

### Cost notes

- `e2-standard-2` costs ~$48/month running 24/7. Stop the instance when not demoing:
  `gcloud compute instances stop accountability-engine --zone=us-west1-a`
- Restart: `gcloud compute instances start accountability-engine --zone=us-west1-a`,
  then `gcloud compute ssh ... --command "cd /opt/accountability-engine && docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d"`

---

## Troubleshooting Docker build

### `input/output error` while exporting/unpacking layers

This is almost always **disk full** or **corrupted Docker storage**, not an app bug. The backend pulls heavy deps via `leann` (includes `pymupdf`, ML libs) — the image is large.

**Check free space** (need **≥10 GB** free before building):

```bash
df -h /
```

**Recover Docker** (do in order):

1. Quit Docker Desktop completely
2. Free space on your Mac (empty Trash, remove old downloads, large unused files)
3. Reopen Docker Desktop → **Troubleshoot** → **Clean / Purge data** (or **Reset to factory defaults** if I/O errors persist)
4. Rebuild once (single shared backend image — not four copies):

```bash
docker compose build api frontend
docker compose up
```

**Why one build:** `api`, `worker`, `beat`, and `discord-bot` share `accountability-engine-backend:latest`. Only `api` triggers the backend build.

### Frontend auth errors

Ensure `frontend/.env` contains `VITE_API_KEY` matching root `.env` `API_KEY`, then `docker compose restart frontend`.

### Frontend cannot reach API inside Docker

Vite proxies to `localhost:8000` inside the frontend container. Run the frontend on the host instead:

```bash
cd frontend && npm install && npm run dev
```

Keep backend services in Docker; open http://localhost:5173.
