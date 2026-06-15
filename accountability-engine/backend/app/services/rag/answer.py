"""RAG-based question answering for Discord @mention queries."""
import re

from app.config import settings
from app.services.llm.gemini_client import generate_structured
from app.services.llm.schemas_qa import DiscordRagAnswer
from app.services.rag import retriever


_MENTION_RE = re.compile(r"<@!?\d+>")


def answer_question(query: str, top_k: int = 5) -> dict:
    """Answer a question using LEANN RAG + Gemini synthesis.

    Returns {"answer": str, "citations": list[dict], "sources_used": int}.
    """
    cleaned = _MENTION_RE.sub("", query).strip()
    if not cleaned:
        return {"answer": "Please ask a question after tagging me.", "citations": [], "sources_used": 0}

    pack = retriever.build_context_pack(
        use_case="discord_qa",
        meeting_id=None,
        query_text=cleaned,
        top_k=top_k,
    )

    no_transcripts = not pack.get("retrieved_transcript_lines")
    no_commitments = not pack.get("retrieved_commitments")
    if no_transcripts and no_commitments:
        return {
            "answer": "I don't have anything indexed about that yet.",
            "citations": [],
            "sources_used": 0,
        }

    result = generate_structured(
        stage="rag_qa",
        user_payload={"question": cleaned, "context": pack},
        response_model=DiscordRagAnswer,
        model=settings.gemini_model,
    )
    parsed = result["parsed"]
    max_chars = settings.discord_rag_max_reply_chars - 32
    answer_text = parsed["answer"][:max_chars]

    return {
        "answer": answer_text,
        "citations": parsed.get("citations", []),
        "sources_used": len(pack.get("retrieved_transcript_lines", []))
                        + len(pack.get("retrieved_commitments", [])),
    }
