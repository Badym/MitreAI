from datetime import datetime
from typing import Any

from beanie import PydanticObjectId, UpdateResponse
from beanie.operators import Set
from bson import ObjectId

from app.models.conversation import Conversation


class ConversationRepository:
    async def get_by_id(self, conversation_id: str) -> Conversation | None:
        if not ObjectId.is_valid(conversation_id):
            return None
        return await Conversation.get(PydanticObjectId(conversation_id))

    async def list_by_user(self, user_id: PydanticObjectId, archived: bool) -> list[Conversation]:
        return (
            await Conversation.find(
                Conversation.user_id == user_id,
                Conversation.is_archived == archived,
            )
            .sort("-updated_at")
            .to_list()
        )

    async def create(self, conversation: Conversation) -> Conversation:
        return await conversation.insert()

    async def update_fields(
        self, conversation_id: PydanticObjectId, fields: dict[str, Any]
    ) -> Conversation | None:
        # Tylko przesłane pola i bez upsertu: rozmowa usunięta w międzyczasie nie wraca (None).
        query = Conversation.find_one(Conversation.id == conversation_id)
        if not fields:
            return await query
        return await query.update(Set(fields), response_type=UpdateResponse.NEW_DOCUMENT)

    async def register_message(
        self, conversation_id: PydanticObjectId, model: str, updated_at: datetime, title: str
    ) -> Conversation | None:
        # Zmienia tylko te pola i niczego nie wstawia: nie cofa zmian zrobionych w czasie odpowiedzi
        # modelu i nie przywraca rozmowy usuniętej w tym czasie (wtedy zwraca None).
        await Conversation.find_one(
            Conversation.id == conversation_id, Conversation.title == ""
        ).update(Set({Conversation.title: title}))
        return await Conversation.find_one(Conversation.id == conversation_id).update(
            Set({Conversation.model: model, Conversation.updated_at: updated_at}),
            response_type=UpdateResponse.NEW_DOCUMENT,
        )

    async def delete(self, conversation: Conversation) -> None:
        await conversation.delete()
