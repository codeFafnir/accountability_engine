from app.config import settings
from app.services.llm import gemini_client
from app.services.llm.schemas import Stage2Output


def run_stage2_resolve(payload: dict) -> dict:
    return gemini_client.generate_structured(
        stage="stage2_resolve",
        user_payload=payload,
        response_model=Stage2Output,
        model=settings.model_for_stage2,
    )
