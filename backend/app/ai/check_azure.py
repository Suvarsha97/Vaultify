"""Check the Azure OpenAI settings in .env, before the app uses them.

Run from the backend folder:
    python -m app.ai.check_azure

It makes three tiny calls (a chat reply, a JSON reply and an embedding) and explains any
problem in plain words. The API key is never printed.
"""

import json
import sys
import time

from app.core.config import get_settings


def _mask(value: str) -> str:
    return "(missing)" if not value else f"set ({len(value)} characters)"


def main() -> int:
    settings = get_settings()
    print("Azure OpenAI settings from .env")
    print(f"  AZURE_OPENAI_ENDPOINT             {settings.azure_openai_endpoint or '(missing)'}")
    print(f"  AZURE_OPENAI_API_KEY              {_mask(settings.azure_openai_api_key)}")
    print(f"  AZURE_OPENAI_API_VERSION          {settings.azure_openai_api_version}")
    print(f"  AZURE_OPENAI_CHAT_DEPLOYMENT      {settings.azure_openai_chat_deployment}")
    print(f"  AZURE_OPENAI_EMBEDDING_DEPLOYMENT {settings.azure_openai_embedding_deployment}")
    if not settings.azure_openai_endpoint or not settings.azure_openai_api_key:
        print("\nAdd AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY to .env first.")
        return 1

    import openai
    from openai import AzureOpenAI

    client = AzureOpenAI(
        azure_endpoint=settings.azure_openai_endpoint,
        api_key=settings.azure_openai_api_key,
        api_version=settings.azure_openai_api_version,
        timeout=30,
        max_retries=0,
    )
    hints = {
        openai.AuthenticationError: "The API key is wrong, or belongs to a different resource.",
        openai.PermissionDeniedError: "This key may not use this deployment.",
        openai.NotFoundError: "The deployment name is wrong (it is the name YOU gave the "
        "deployment in Azure AI Foundry, not always the model name), or the API version "
        "is not supported.",
        openai.APIConnectionError: "Cannot reach the endpoint. Check AZURE_OPENAI_ENDPOINT "
        "(https://<resource>.openai.azure.com/) and the network.",
        openai.RateLimitError: "Quota or rate limit reached. Wait a minute or ask for more quota.",
        openai.BadRequestError: "Azure refused the request (often the API version is too old).",
    }

    def run(name, call):
        started = time.perf_counter()
        try:
            result = call()
        except openai.OpenAIError as error:
            hint = next((h for kind, h in hints.items() if isinstance(error, kind)), "")
            print(f"  [FAIL] {name}: {type(error).__name__}. {hint}")
            return None
        print(f"  [ OK ] {name} ({(time.perf_counter() - started) * 1000:.0f} ms)")
        return result

    print("\nTests")
    chat = run(
        "chat reply",
        lambda: client.chat.completions.create(
            model=settings.azure_openai_chat_deployment,
            messages=[{"role": "user", "content": "Reply with the single word OK."}],
            max_tokens=5,
            temperature=0,
        ),
    )
    if chat:
        print(f"         model: {chat.model}, reply: {chat.choices[0].message.content!r}")

    structured = run(
        "JSON reply",
        lambda: client.chat.completions.create(
            model=settings.azure_openai_chat_deployment,
            messages=[{"role": "user", "content": 'Return the JSON object {"status": "ok"}.'}],
            response_format={"type": "json_object"},
            max_tokens=20,
            temperature=0,
        ),
    )
    if structured:
        print(f"         parsed: {json.loads(structured.choices[0].message.content)}")

    embedding = run(
        "embedding",
        lambda: client.embeddings.create(
            model=settings.azure_openai_embedding_deployment, input=["ATM did not give cash"]
        ),
    )
    if embedding:
        print(f"         vector size: {len(embedding.data[0].embedding)}")

    ok = bool(chat and structured and embedding)
    print("\nAll good: Azure OpenAI is ready." if ok else "\nFix the failed test(s) above.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
