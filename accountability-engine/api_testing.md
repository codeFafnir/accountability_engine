# API Testing Guide

All requests require `X-API-Key` header. Default dev key: `dev-api-key-change-me`.

Set these variables before running commands:

```bash
BASE=http://localhost:8000/api/v1
KEY=dev-api-key-change-me
# Replace these after running ingest:
MEETING_ID=<uuid>
COMMITMENT_ID=<uuid>
PERSON_ID=<uuid>
```

---

## Health Check

```bash
curl -s http://localhost:8000/health
```

---

## Meetings

### Ingest a VTT file

```bash
curl -s -X POST "$BASE/meetings/ingest" \
  -H "X-API-Key: $KEY" \
  -F "file=@fixtures/enterprise_deadline_meeting.vtt" \
  -F "title=Enterprise Deadline Meeting" \
  -F "occurred_at=2026-05-27T10:00:00Z" | jq .
```

Response fields: `meeting_id`, `segment_count`, `speaker_labels`, `unresolved_speakers`, `commitment_count`, `pending_identity_count`.

### List all meetings

```bash
curl -s "$BASE/meetings" -H "X-API-Key: $KEY" | jq .
```

### Get meeting detail

```bash
curl -s "$BASE/meetings/$MEETING_ID" -H "X-API-Key: $KEY" | jq .
```

Response includes: `meeting`, `segments`, `commitments` (with `meeting_title`), `speakers`.

### Delete a meeting

```bash
curl -s -X DELETE "$BASE/meetings/$MEETING_ID" -H "X-API-Key: $KEY" -w "%{http_code}"
# Expect 204
```

---

## Discord Messaging Pipeline

### Validate and send commitments to Discord (manual trigger)

```bash
curl -s -X POST "$BASE/meetings/$MEETING_ID/send-commitments" \
  -H "X-API-Key: $KEY" | jq .
```

**If any owner lacks a Discord ID**, the response is HTTP 422:

```json
{
  "detail": {
    "message": "Some teammates are not configured for Discord",
    "missing": [
      {"commitment_id": "...", "reason": "no_discord_id", "owner_name": "Jake Smith"}
    ]
  }
}
```

Fix: add the teammate via `POST /team` with their `discord_user_id`, then retry.

**Success response:**

```json
{
  "meeting_id": "...",
  "sent_count": 3,
  "skipped_count": 0,
  "sent_at": "2026-05-27T17:00:00Z",
  "channel_results": [...]
}
```

### Full Discord pipeline test sequence

```bash
# 1. Ingest a meeting
MEETING_ID=$(curl -s -X POST "$BASE/meetings/ingest" \
  -H "X-API-Key: $KEY" \
  -F "file=@fixtures/enterprise_deadline_meeting.vtt" \
  -F "title=Discord Test" \
  | jq -r .meeting_id)
echo "Meeting: $MEETING_ID"

# 2. Check resolved speakers
curl -s "$BASE/meetings/$MEETING_ID/speakers" -H "X-API-Key: $KEY" | jq .

# 3. Ensure all speakers are in the team with discord_user_id set
curl -s "$BASE/team" -H "X-API-Key: $KEY" | jq '.members[] | {name: .display_name, discord: .discord_user_id}'

# 4. Add missing teammate if needed (see Team section below)

# 5. Attempt send (will fail with 422 if discord IDs are missing)
curl -s -X POST "$BASE/meetings/$MEETING_ID/send-commitments" \
  -H "X-API-Key: $KEY" | jq .
```

---

## Commitments

### List pending identity commitments

```bash
curl -s "$BASE/commitments/pending-identity" -H "X-API-Key: $KEY" | jq .
```

### Get commitment audit trail

```bash
curl -s "$BASE/commitments/$COMMITMENT_ID/audit" -H "X-API-Key: $KEY" | jq .
```

Response includes: `commitment` (with `meeting_title`), `citation`, `extraction`, `calendar_context`, `follow_ups`, `status_updates`, `audit_events`.

### Edit commitment description and deadline

```bash
curl -s -X PATCH "$BASE/commitments/$COMMITMENT_ID" \
  -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d '{"description": "Updated: deploy backend API integration", "deadline_at": "2026-05-29T00:00:00Z"}' \
  | jq .
```

### Update commitment status

```bash
curl -s -X PATCH "$BASE/commitments/$COMMITMENT_ID/status" \
  -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d '{"status": "completed", "note": "Merged and deployed"}' | jq .
```

Valid statuses: `open`, `on_track`, `approaching`, `due_today`, `overdue`, `completed`, `renegotiated`, `disputed`, `withdrawn`, `pending_identity`.

### Assign owner to pending commitment

```bash
curl -s -X POST "$BASE/commitments/$COMMITMENT_ID/assign-owner" \
  -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d "{\"person_id\": \"$PERSON_ID\"}" | jq .
```

### Resolve a dispute

```bash
curl -s -X POST "$BASE/commitments/$COMMITMENT_ID/resolve-dispute" \
  -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d '{"resolution": "confirmed in standup", "new_status": "open"}' | jq .
```

### Check for duplicate commitments (TF-IDF scan)

```bash
curl -s "$BASE/commitments/check-duplicates" -H "X-API-Key: $KEY" | jq .
```

Response: `{"pairs": [{"commitment_a": {...}, "commitment_b": {...}}]}`.

### Manually merge two commitments

```bash
curl -s -X POST "$BASE/commitments/merge" \
  -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d "{\"canonical_id\": \"$CANONICAL_ID\", \"duplicate_id\": \"$DUPLICATE_ID\"}" | jq .
```

This adds `duplicate`'s owner as a co-owner on `canonical` and logs a merge event.

---

## Speakers

### List speakers for a meeting

```bash
curl -s "$BASE/meetings/$MEETING_ID/speakers" -H "X-API-Key: $KEY" | jq .
```

### Confirm speaker identity (link label to existing person)

```bash
curl -s -X POST "$BASE/meetings/$MEETING_ID/speakers/confirm" \
  -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d "{\"transcript_label\": \"Alex Chen\", \"person_id\": \"$PERSON_ID\"}" | jq .
```

### Confirm and create new person from speaker label

```bash
curl -s -X POST "$BASE/meetings/$MEETING_ID/speakers/confirm-create" \
  -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "transcript_label": "Alex Chen",
    "display_name": "Alex Chen",
    "email": "alex@example.com",
    "transcript_aliases": ["Alex", "A. Chen"]
  }' | jq .
```

---

## Team (People)

### List team members

```bash
curl -s "$BASE/team" -H "X-API-Key: $KEY" | jq .
```

### Add a team member

```bash
curl -s -X POST "$BASE/team" \
  -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "display_name": "Jake Smith",
    "email": "jake@example.com",
    "discord_user_id": "100001",
    "transcript_aliases": ["Jake", "J. Smith"]
  }' | jq .
```

### Delete a team member

```bash
curl -s -X DELETE "$BASE/team/$PERSON_ID" -H "X-API-Key: $KEY" -w "%{http_code}"
```

---

## Commitment Graph

```bash
curl -s "$BASE/graph" -H "X-API-Key: $KEY" | jq '{node_count: (.nodes | length), edge_count: (.edges | length)}'
```

Nodes have `type` (`person` or `commitment`), `status`, `deadline_at`, `meeting_id`, `meeting_title`.
Edges have `type` (`owns` or `blocked_by`). Commitments with multiple `owns` edges appear as shared tasks in the UI.

---

## RAG Search

### Search across transcripts and commitments

```bash
curl -s -X POST "$BASE/rag/search" \
  -H "X-API-Key: $KEY" \
  -H "Content-Type: application/json" \
  -d '{"query": "vendor API integration deadline", "corpus": "all", "top_k": 5}' | jq .
```

### RAG index status

```bash
curl -s "$BASE/rag/status" -H "X-API-Key: $KEY" | jq .
```

---

## Google Calendar

### Connect Google Calendar (OAuth)

Open in browser:

```
http://localhost:8000/api/v1/oauth/google/connect
```

### Get calendar for a person

```bash
curl -s "$BASE/people/$PERSON_ID/calendar" -H "X-API-Key: $KEY" | jq .
```

---

## Tips

- Run `alembic upgrade head` from `backend/` after pulling new migrations.
- Celery workers run Stage 2 resolution after each ingest; Discord sends are **manual only** (no auto-send after ingest).
- Use `docker-compose up` to start Postgres and Redis.
- Logs for Discord sends are at `INFO` level in the backend process.
