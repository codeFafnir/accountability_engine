from app.config import settings
from app.services.llm import gemini_client
from app.services.llm.schemas import Stage3Output


def run_stage3_followup(payload: dict) -> dict:
    return gemini_client.generate_structured(
        stage="stage3_followup",
        user_payload=payload,
        response_model=Stage3Output,
        model=settings.model_for_stage3,
    )
