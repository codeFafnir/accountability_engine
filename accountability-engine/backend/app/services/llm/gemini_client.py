import json
import re
import time
import uuid
from pathlib import Path
from typing import Any, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import settings
from app.services.llm.rate_limit import check_and_increment

T = TypeVar("T", bound=BaseModel)


def _load_prompt(stage: str) -> str:
    prompt_path = Path(settings.resolved_prompts_dir) / f"{stage}.txt"
    if prompt_path.exists():
        return prompt_path.read_text(encoding="utf-8")
    return f"You are the {stage} assistant. Return structured JSON only."


from app.services.guardrails.sensitivity import is_informal_text


MOCK_EXTRACTION_RULES: list[tuple[str, str, str, list[str]]] = [
    (r"api spec", "Deliver API spec", "2026-05-23", []),
    (r"deployment checklist", "Update deployment checklist", "2026-05-23", []),
    (r"vendor integration", "Vendor integration doc", "2026-05-27", []),
    (r"security review", "Finalize security review", "2026-06-01", []),
    (r"ship the dashboard", "Ship dashboard", "2026-05-26", ["Jake Smith"]),
    (r"runbook", "Send runbook to ops", "2026-05-22", []),
    (r"weekly metrics", "Publish weekly metrics report", "2026-05-24", []),
    (r"budget numbers", "Send budget numbers", "2026-05-21", []),
    (r"contract redlines", "Follow up on contract redlines", "2026-05-30", []),
]


def _mock_stage1(user_payload: dict) -> dict:
    segments = user_payload.get("transcript_segments", [])
    commitments = []
    seen_descriptions: set[str] = set()

    for seg in segments:
        text = seg.get("text", "")
        speaker = seg.get("speaker_label", "Unknown")
        if is_informal_text(text):
            continue

        for pattern, description, deadline, dependents in MOCK_EXTRACTION_RULES:
            if not re.search(pattern, text, re.IGNORECASE):
                continue
            if description in seen_descriptions and speaker != seg.get("speaker_label"):
                continue
            seen_descriptions.add(description)
            commitments.append(
                {
                    "owner": {"speaker_label": speaker},
                    "description": description,
                    "deadline": {"date": deadline, "inferred": False},
                    "dependents": [{"speaker_label": d} for d in dependents],
                    "transcript_ref": {
                        "speaker_label": speaker,
                        "quote": text,
                        "segment_index": seg.get("segment_index"),
                    },
                    "confidence": 0.9,
                    "informal": False,
                }
            )
            break

    return {"commitments": commitments}


def _mock_for_stage(stage: str, user_payload: dict) -> dict:
    if stage == "stage1_extract":
        return _mock_stage1(user_payload)
    if stage == "stage2_resolve":
        return {"actions": []}
    if stage == "stage3_followup":
        items = user_payload.get("items", [])
        messages = [
            {
                "commitment_id": item["commitment_id"],
                "tone_level": item.get("tone_level", 1),
                "body": f"Reminder: {item.get('description', 'your commitment')}",
                "include_citation": True,
            }
            for item in items
        ]
        return {"messages": messages}
    if stage == "stage4_renegotiate":
        return {
            "patch": {
                "new_deadline_at": None,
                "new_status": "renegotiated",
                "blocker_note": user_payload.get("user_reply", ""),
            },
            "owner_confirmation_message": "Got it, updated your commitment.",
            "dependent_notifications": [],
        }
    if stage == "rag_qa":
        context = user_payload.get("context", {})
        lines = context.get("retrieved_transcript_lines", [])[:3]
        commitments = context.get("retrieved_commitments", [])[:3]
        parts = [t.get("text", "") for t in lines if t.get("text")] + [
            c.get("description", "") for c in commitments if c.get("description")
        ]
        answer_text = " | ".join(parts[:3]) if parts else "No indexed content found."
        return {"answer": answer_text[:1500], "citations": []}
    return {}


def generate_structured(
    stage: str,
    user_payload: dict[str, Any],
    response_model: type[T],
    model: str,
) -> dict[str, Any]:
    system_prompt = _load_prompt(stage)
    request_id = str(uuid.uuid4())

    check_and_increment(stage)

    if not settings.gemini_api_key:
        parsed = _mock_for_stage(stage, user_payload)
        validated = response_model.model_validate(parsed)
        return {
            "parsed": validated.model_dump(),
            "raw_text": json.dumps(parsed),
            "model": "mock",
            "usage": {"prompt_tokens": 0, "completion_tokens": 0},
            "request_id": request_id,
        }

    client = genai.Client(api_key=settings.gemini_api_key)
    schema = response_model.model_json_schema()
    prompt = f"{system_prompt}\n\nInput JSON:\n{json.dumps(user_payload, default=str)}"

    last_error: Exception | None = None
    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
            raw_text = response.text or "{}"
            parsed = json.loads(raw_text)
            validated = response_model.model_validate(parsed)
            usage = getattr(response, "usage_metadata", None)
            return {
                "parsed": validated.model_dump(),
                "raw_text": raw_text,
                "model": model,
                "usage": {
                    "prompt_tokens": getattr(usage, "prompt_token_count", 0) if usage else 0,
                    "completion_tokens": getattr(usage, "candidates_token_count", 0) if usage else 0,
                },
                "request_id": request_id,
            }
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                time.sleep(1.5)
            else:
                raise last_error from exc

    raise RuntimeError("Gemini call failed")
