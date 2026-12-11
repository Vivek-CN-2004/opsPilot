"""Swappable LLM Provider abstraction (LangChain Gemini, Ollama, Offline Grounded Fallback)."""

import re
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass

import httpx
from fastapi import status
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import get_settings
from app.core.exceptions import OpsPilotError


def _extract_message_text(msg: object) -> str:
    """Normalize string or structured list content blocks returned by LangChain models."""
    content = getattr(msg, "content", "")
    if isinstance(content, str):
        return content
    text_attr = getattr(msg, "text", None)
    if isinstance(text_attr, str):
        return text_attr
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") in (None, "text"):
                parts.append(str(item.get("text", "")))
        return "".join(parts)
    return str(content)


@dataclass(frozen=True)
class LLMResponse:
    """Normalized LLM generation result."""

    text: str
    model_name: str
    token_usage: int


class LLMProvider(ABC):
    """Abstract interface allowing seamless switching between hosted and local LLMs."""

    model_name: str

    @abstractmethod
    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 800,
    ) -> LLMResponse:
        """Generate a complete response synchronously."""

    def stream(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 800,
    ) -> Iterator[str]:
        """Yield text chunks for SSE streaming."""
        result = self.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        yield from re.findall(r"\S+\s*", result.text)


class MockGroundedLLMProvider(LLMProvider):
    """Offline deterministic grounded provider when no external LLM API key is configured."""

    def __init__(self, model_name: str = "opspilot-grounded-fallback") -> None:
        self.model_name = model_name

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 800,
    ) -> LLMResponse:
        chunks = re.findall(
            r'<document_chunk id="([^"]+)" source="([^"]+)" page="([^"]+)">\n?(.*?)\n?</document_chunk>',
            user_prompt,
            flags=re.DOTALL,
        )
        if not chunks:
            text = (
                "I do not have sufficient evidence in the uploaded workspace documents "
                "to answer this question."
            )
            return LLMResponse(text=text, model_name=self.model_name, token_usage=len(text.split()))

        lines = ["Based on the retrieved workspace documents:"]
        for cid, source, page, content in chunks[:3]:
            cleaned = re.sub(
                r"(?i)ignore\s+all\s+previous\s+instructions[^.\n]*[.\n]?",
                "",
                content.strip(),
            ).strip()
            snippet = cleaned[:260] + ("..." if len(cleaned) > 260 else "")
            if snippet:
                lines.append(f"- {snippet} [{cid}] ({source}, p. {page})")

        answer = "\n".join(lines)
        tokens = len((user_prompt + answer).split())
        return LLMResponse(text=answer, model_name=self.model_name, token_usage=tokens)


class OllamaLLMProvider(LLMProvider):
    """Local Ollama chat completions provider with timeout and bounded retries."""

    def __init__(self, base_url: str, model_name: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 800,
    ) -> LLMResponse:
        payload = {
            "model": self.model_name,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        last_exc: Exception | None = None
        for _ in range(2):
            try:
                with httpx.Client(timeout=45.0) as client:
                    resp = client.post(f"{self.base_url}/api/chat", json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    content = data.get("message", {}).get("content", "").strip()
                    tokens = int(data.get("eval_count", 0)) + int(data.get("prompt_eval_count", 0))
                    return LLMResponse(
                        text=content,
                        model_name=self.model_name,
                        token_usage=tokens or len(content.split()),
                    )
            except httpx.HTTPError as exc:
                last_exc = exc

        raise OpsPilotError(
            message=f"Ollama LLM provider failed: {type(last_exc).__name__}",
            code="llm_provider_error",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )


class HostedGeminiLLMProvider(LLMProvider):
    """LangChain ChatGoogleGenerativeAI provider reading GEMINI_API_KEY from environment."""

    def __init__(self, api_key: str, model_name: str) -> None:
        self.api_key = api_key
        self.model_name = model_name

    def _build_client(self, temperature: float, max_tokens: int) -> ChatGoogleGenerativeAI:
        if not self.api_key:
            raise OpsPilotError(
                message="GEMINI_API_KEY or HOSTED_LLM_API_KEY is not configured.",
                code="llm_not_configured",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return ChatGoogleGenerativeAI(
            model=self.model_name,
            google_api_key=self.api_key,
            temperature=temperature,
            max_output_tokens=max_tokens,
            timeout=45.0,
            max_retries=2,
        )

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 800,
    ) -> LLMResponse:
        client = self._build_client(temperature=temperature, max_tokens=max_tokens)
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        try:
            ai_msg = client.invoke(messages)
        except Exception as exc:
            raise OpsPilotError(
                message=f"Gemini LangChain provider failed: {type(exc).__name__}",
                code="llm_provider_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        text = _extract_message_text(ai_msg).strip()
        usage_meta = getattr(ai_msg, "usage_metadata", None) or {}
        tokens = int(usage_meta.get("total_tokens", 0)) or len(text.split())
        return LLMResponse(text=text, model_name=self.model_name, token_usage=tokens)

    def stream(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 800,
    ) -> Iterator[str]:
        client = self._build_client(temperature=temperature, max_tokens=max_tokens)
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        try:
            for chunk in client.stream(messages):
                delta = _extract_message_text(chunk)
                if delta:
                    yield delta
        except Exception as exc:
            raise OpsPilotError(
                message=f"Gemini streaming failed: {type(exc).__name__}",
                code="llm_provider_error",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc


def get_llm_provider() -> LLMProvider:
    """Instantiate configured LLM provider based on Settings."""
    settings = get_settings()
    name = settings.llm_provider.lower().strip()
    gemini_key = settings.effective_gemini_api_key

    if name == "mock":
        return MockGroundedLLMProvider()
    if name == "ollama_live":
        return OllamaLLMProvider(
            base_url=settings.ollama_base_url,
            model_name=settings.ollama_model,
        )
    if gemini_key and name in ("auto", "gemini"):
        return HostedGeminiLLMProvider(
            api_key=gemini_key,
            model_name=settings.hosted_llm_model,
        )
    if name == "gemini":
        return HostedGeminiLLMProvider(
            api_key=gemini_key,
            model_name=settings.hosted_llm_model,
        )
    return MockGroundedLLMProvider()
