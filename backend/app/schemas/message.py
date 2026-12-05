from datetime import datetime
from typing import Annotated, Any

from beanie import PydanticObjectId
from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from app.models.message import MessageRole
from app.schemas.conversation import ConversationResponse


def require_visible_text(prompt: str) -> str:
    # Pydantic obcina białe znaki według Unicode, a Python uznaje za nie też np. \x1c.
    # Bez tego prompt z samych takich znaków przechodziłby walidację, choć nic w nim nie widać.
    if not prompt.strip():
        raise ValueError("Wiadomość nie może być pusta")
    return prompt


Prompt = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=20000),
    AfterValidator(require_visible_text),
]


class MessageCreateForm(BaseModel):
    content: Prompt
    model: str | None = None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: PydanticObjectId
    conversation_id: PydanticObjectId
    role: MessageRole
    content: str
    model: str | None
    tokens_in: int | None
    tokens_out: int | None
    analysis: dict[str, Any] | None
    created_at: datetime


class SendMessageResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse
    conversation: ConversationResponse
