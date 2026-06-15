from pydantic import BaseModel


class RagCitation(BaseModel):
    type: str  # "transcript" or "commitment"
    id: str
    quote: str


class DiscordRagAnswer(BaseModel):
    answer: str
    citations: list[RagCitation] = []
