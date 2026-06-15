from app.config import settings
from app.services.llm import gemini_client
from app.services.llm.schemas import Stage1Output


def run_stage1_extract(payload: dict) -> dict:
    return gemini_client.generate_structured(
        stage="stage1_extract",
        user_payload=payload,
        response_model=Stage1Output,
        model=settings.model_for_stage1,
    )
