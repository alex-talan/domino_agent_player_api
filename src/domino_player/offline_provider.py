from __future__ import annotations

from typing import Any, NoReturn, TypeVar

from llm_providers.domain.entities.chat_message import ChatMessage
from llm_providers.domain.ports.llm_provider import LlmProvider

T = TypeVar("T")


class OfflineProviderError(RuntimeError):
    """Raised for every call so each turn takes the logged deterministic fallback."""


class OfflineLlmProvider(LlmProvider):
    """Test-only provider (``AI_CORE_PROVIDER=offline``) that never contacts a model.

    It exists for integration and smoke tests that must not spend tokens. Every
    decision is logged with ``source=fallback`` and
    ``failure_category=OfflineProviderError``, so it never masquerades as an LLM move.
    """

    def get_llm(self) -> Any:
        return None

    async def invoke(self, messages: list[ChatMessage]) -> ChatMessage:
        self._fail()

    async def invoke_structured(
        self, messages: list[ChatMessage], output_type: type[T]
    ) -> T:
        self._fail()

    @staticmethod
    def _fail() -> NoReturn:
        raise OfflineProviderError("offline provider configured; using fallback")
