import logging
from dataclasses import dataclass

from app.core.exceptions import AppError, ModelUnavailableError, NotFoundError
from app.llm.provider import LLMProvider, ModelReply
from app.models.conversation import Conversation
from app.models.message import Message, MessageRole
from app.models.user import User
from app.repositories.message_repository import MessageRepository
from app.services.conversation_service import ConversationService
from app.services.model_service import ModelService

logger = logging.getLogger(__name__)

MODEL_FAILURE_MESSAGE = "Model nie odpowiada. Spróbuj ponownie za chwilę."


@dataclass(frozen=True)
class SentMessage:
    user_message: Message
    assistant_message: Message
    conversation: Conversation


class MessageService:
    def __init__(
        self,
        conversations: ConversationService,
        messages: MessageRepository,
        models: ModelService,
        provider: LLMProvider,
        history_limit: int,
    ) -> None:
        self._conversations = conversations
        self._messages = messages
        self._models = models
        self._provider = provider
        self._history_limit = history_limit

    async def list_messages(self, user: User, conversation_id: str) -> list[Message]:
        conversation = await self._conversations.get_conversation(user, conversation_id)
        return await self._messages.list_by_conversation(conversation.id)

    async def send_message(
        self, user: User, conversation_id: str, content: str, model: str | None
    ) -> SentMessage:
        conversation = await self._conversations.get_conversation(user, conversation_id)
        model = self._models.resolve(model or conversation.model)

        user_message = Message(
            conversation_id=conversation.id, role=MessageRole.USER, content=content
        )
        earlier = await self._messages.list_recent(conversation.id, self._history_limit - 1)
        reply = await self._generate_reply(model, [*earlier, user_message])

        user_message = await self._messages.create(user_message)
        assistant_message = await self._messages.create(
            Message(
                conversation_id=conversation.id,
                role=MessageRole.ASSISTANT,
                content=reply.content,
                model=model,
                tokens_in=reply.tokens_in,
                tokens_out=reply.tokens_out,
                analysis=reply.analysis,
            )
        )
        try:
            conversation = await self._conversations.register_message(conversation, model, content)
        except NotFoundError:
            # Rozmowę usunięto w czasie odpowiedzi modelu: wiadomości nie mogą zostać bez niej.
            await self._messages.delete_by_conversation(conversation.id)
            raise
        return SentMessage(user_message, assistant_message, conversation)

    async def _generate_reply(self, model: str, history: list[Message]) -> ModelReply:
        try:
            return await self._provider.generate(model, history)
        except AppError:
            raise
        except Exception as error:
            logger.exception("Błąd dostawcy modelu %s", model)
            raise ModelUnavailableError(MODEL_FAILURE_MESSAGE) from error
