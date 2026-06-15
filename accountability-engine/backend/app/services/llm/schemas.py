from pydantic import BaseModel, Field


class Stage1Owner(BaseModel):
    speaker_label: str


class Stage1Deadline(BaseModel):
    date: str | None = None
    inferred: bool = False


class Stage1Dependent(BaseModel):
    speaker_label: str


class Stage1TranscriptRef(BaseModel):
    speaker_label: str
    quote: str
    segment_index: int | None = None


class Stage1Commitment(BaseModel):
    owner: Stage1Owner
    description: str
    deadline: Stage1Deadline = Field(default_factory=Stage1Deadline)
    dependents: list[Stage1Dependent] = Field(default_factory=list)
    transcript_ref: Stage1TranscriptRef
    confidence: float = 0.0
    informal: bool = False


class Stage1Output(BaseModel):
    commitments: list[Stage1Commitment] = Field(default_factory=list)


class Stage2Action(BaseModel):
    new_commitment_id: str
    action: str
    existing_commitment_id: str | None = None
    rationale: str = ""
    overload_warning: bool = False


class Stage2Output(BaseModel):
    actions: list[Stage2Action] = Field(default_factory=list)


class Stage3Message(BaseModel):
    commitment_id: str
    tone_level: int
    body: str
    include_citation: bool = True


class Stage3Output(BaseModel):
    messages: list[Stage3Message] = Field(default_factory=list)


class Stage4Patch(BaseModel):
    new_deadline_at: str | None = None
    new_status: str | None = None
    blocker_note: str | None = None


class Stage4DependentNotification(BaseModel):
    person_id: str
    message: str


class Stage4Output(BaseModel):
    patch: Stage4Patch
    owner_confirmation_message: str = ""
    dependent_notifications: list[Stage4DependentNotification] = Field(default_factory=list)
