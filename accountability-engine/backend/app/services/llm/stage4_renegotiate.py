from app.config import settings
from app.services.llm import gemini_client
from app.services.llm.schemas import Stage4Output


def run_stage4_renegotiate(payload: dict) -> dict:
    return gemini_client.generate_structured(
        stage="stage4_renegotiate",
        user_payload=payload,
        response_model=Stage4Output,
        model=settings.model_for_stage4,
    )
