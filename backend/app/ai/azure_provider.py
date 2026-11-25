"""The real AI: Azure OpenAI gpt-4o, behind the same interface as the stand-in provider.

Every Azure failure is turned into an AIError with a category (timeout, quota,
content_filter, invalid_output, unknown), so the pipeline handles it exactly like the
stand-in's simulated failures: the ticket is still saved and goes to manual triage.
"""

import openai
from openai import AzureOpenAI

from app.ai import prompts
from app.ai.provider import AIError, ChatTurn, DraftRequest, ProviderResponse
from app.core.config import get_settings
from app.db.enums import ErrorCategory


def _is_content_filter(error: openai.BadRequestError) -> bool:
    """Azure's content filter: code "content_filter", or its "content management policy" text."""
    text = f"{getattr(error, 'code', '')} {getattr(error, 'message', '')} {error}".lower()
    return "content_filter" in text or "content management policy" in text


class AzureProvider:
    # Recorded on every AI run, so results can be traced back to the exact prompts.
    prompt_version = prompts.TRIAGE_VERSION
    chat_prompt_version = prompts.CHAT_VERSION
    understands_chat = True  # Penny asks gpt-4o what a message means (after the safety rules)

    def __init__(self, client: AzureOpenAI | None = None):
        settings = get_settings()
        self.model_id = settings.azure_openai_chat_deployment
        self._client = client or AzureOpenAI(
            azure_endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key,
            api_version=settings.azure_openai_api_version,
            timeout=settings.azure_timeout_seconds,
            max_retries=1,  # one quick retry for brief network blips, then give up
        )

    # ---- the three calls the app makes ----
    def analyze_ticket(self, subject: str, redacted_text: str, product: str) -> ProviderResponse:
        return self._complete(
            prompts.triage_messages(subject, redacted_text, product),
            max_tokens=400,
            temperature=0,
            json_mode=True,
        )

    def draft_reply(self, request: DraftRequest) -> ProviderResponse:
        return self._complete(prompts.draft_messages(request), max_tokens=500, temperature=0.2)

    def chat_reply(self, turn: ChatTurn) -> ProviderResponse:
        return self._complete(prompts.chat_messages(turn), max_tokens=200, temperature=0.6)

    def suggest_persona(self, options: dict) -> ProviderResponse:
        """A demo customer persona as JSON (no personal data is ever sent)."""
        return self._complete(
            prompts.persona_messages(options), max_tokens=250, temperature=0.9, json_mode=True
        )

    def summarize_incident(self, texts: list[str]) -> ProviderResponse:
        """Title, description, common complaints and a suggested reply, as JSON."""
        return self._complete(
            prompts.incident_messages(texts), max_tokens=500, temperature=0.2, json_mode=True
        )

    def understand_chat(self, message: str) -> ProviderResponse:
        """What a chat message is about: {"kind": ..., "intent": ...} as JSON."""
        return self._complete(
            prompts.understand_messages(message), max_tokens=120, temperature=0, json_mode=True
        )

    # ---- one place that calls Azure and translates its errors ----
    def _complete(
        self, messages: list[dict], max_tokens: int, temperature: float, json_mode: bool = False
    ) -> ProviderResponse:
        extra = {"response_format": {"type": "json_object"}} if json_mode else {}
        try:
            response = self._client.chat.completions.create(
                model=self.model_id,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                **extra,
            )
        except openai.APITimeoutError as error:
            raise AIError(ErrorCategory.TIMEOUT, "Azure OpenAI timed out") from error
        except openai.RateLimitError as error:
            raise AIError(ErrorCategory.QUOTA, "Azure OpenAI rate limit or quota") from error
        except openai.BadRequestError as error:
            if _is_content_filter(error):
                raise AIError(ErrorCategory.CONTENT_FILTER, "blocked by content filter") from error
            raise AIError(ErrorCategory.UNKNOWN, "Azure OpenAI refused the request") from error
        except openai.OpenAIError as error:
            raise AIError(ErrorCategory.UNKNOWN, type(error).__name__) from error

        choice = response.choices[0]
        if choice.finish_reason == "content_filter":
            raise AIError(ErrorCategory.CONTENT_FILTER, "answer blocked by content filter")
        content = (choice.message.content or "").strip()
        if not content:
            raise AIError(ErrorCategory.INVALID_OUTPUT, "empty answer")
        usage = response.usage
        return ProviderResponse(
            content,
            usage.prompt_tokens if usage else None,
            usage.completion_tokens if usage else None,
        )
