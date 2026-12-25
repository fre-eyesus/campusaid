"""Language model providers (ARCHITECTURE.md D7). Every call returns a validated object."""

import re
import time
from typing import Any, Literal, Protocol

import openai
from openai.types.chat import ChatCompletion
from pydantic import BaseModel, ConfigDict, ValidationError

from app.core.config import Settings

MAX_ATTEMPTS = 3
RETRY_PAUSE_SECONDS = 0.5


class LLMError(Exception):
    """The model could not produce a usable reply."""


class LLMDeclinedError(LLMError):
    """The model or its safety filter declined to reply."""


class StandaloneQuestion(BaseModel):
    """A follow-up rewritten so it can be searched without the conversation."""

    model_config = ConfigDict(extra="forbid")

    question: str


class ModelAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answerable: bool
    answer: str
    used_sources: list[str]
    conflict: bool


class Deadline:
    """Time left for one user request, shared by every provider call it makes."""

    def __init__(self, seconds: float) -> None:
        self._end = time.monotonic() + seconds

    def remaining(self) -> float:
        return self._end - time.monotonic()


class LLMProvider(Protocol):
    model: str

    def generate[T: BaseModel](
        self, *, system: str, user: str, output: type[T], deadline: Deadline
    ) -> T: ...


class OpenAILLMProvider:
    """Any API compatible with OpenAI chat completions."""

    def __init__(
        self,
        client: openai.OpenAI,
        model: str,
        *,
        timeout: float,
        temperature: float | None,
        response_format: Literal["json_schema", "json_object"],
    ) -> None:
        self.client = client
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.response_format = response_format

    def _format(self, output: type[BaseModel]) -> dict[str, Any]:
        if self.response_format == "json_object":
            return {"type": "json_object"}
        return {
            "type": "json_schema",
            "json_schema": {
                "name": output.__name__,
                "schema": output.model_json_schema(),
                "strict": True,
            },
        }

    def generate[T: BaseModel](
        self, *, system: str, user: str, output: type[T], deadline: Deadline
    ) -> T:
        failure = "ran out of time"
        for attempt in range(MAX_ATTEMPTS):
            if attempt:
                time.sleep(RETRY_PAUSE_SECONDS * attempt)
            remaining = deadline.remaining()
            if remaining < 1:
                break
            try:
                return self._call(system, user, output, min(self.timeout, remaining))
            except (
                openai.APIConnectionError,
                openai.RateLimitError,
                openai.InternalServerError,
                ValidationError,
            ) as exc:
                # A malformed reply is worth another try too. Only the error type is kept:
                # messages can contain the prompt.
                failure = type(exc).__name__
            except openai.OpenAIError as exc:
                raise LLMError(f"The model rejected the request ({type(exc).__name__}).") from None
        raise LLMError(f"The model is unavailable ({failure}).")

    def _call[T: BaseModel](self, system: str, user: str, output: type[T], timeout: float) -> T:
        request: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": self._format(output),
            "timeout": timeout,
        }
        if self.temperature is not None:
            request["temperature"] = self.temperature
        response: ChatCompletion = self.client.chat.completions.create(**request)
        # Some compatible servers return no choices; treated as a malformed reply.
        choice = response.choices[0] if response.choices else None
        if choice is not None and (
            choice.message.refusal or choice.finish_reason == "content_filter"
        ):
            raise LLMDeclinedError("The model declined to answer.")
        return output.model_validate_json((choice.message.content if choice else None) or "")


_STOPWORDS = frozenset(
    re.findall(
        r"\w+",
        """a an and are as at be by can do does for from get have how i if in is it many may must
        my of on or that the their them then there this to was what when where which who will
        with you your""",
    )
)


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower())} - _STOPWORDS


class FakeLLMProvider:
    """Offline stand-in for development and tests: quotes the source sentence that shares the
    most words with the question, or says it can't answer. It does not understand language."""

    model = "fake-extractive"

    def generate[T: BaseModel](
        self, *, system: str, user: str, output: type[T], deadline: Deadline
    ) -> T:
        question = self._tag(user, "question")
        if output is StandaloneQuestion:
            earlier = re.findall(r"^Student: (.+)$", self._tag(user, "conversation"), re.M)
            return output.model_validate({"question": " ".join([*earlier[-1:], question])})

        wanted = _words(question)
        best: tuple[int, str, str] = (0, "", "")
        for label, body in re.findall(r'<source id="(S\d+)"[^>]*>\n(.*?)\n</source>', user, re.S):
            for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
                score = len(wanted & _words(sentence))
                if score > best[0] and sentence.endswith("."):
                    best = (score, label, sentence)
        score, label, sentence = best
        found = score >= 2 and score * 2 >= len(wanted)
        return output.model_validate(
            {
                "answerable": found,
                "answer": f"{sentence} [{label}]" if found else "",
                "used_sources": [label] if found else [],
                "conflict": False,
            }
        )

    @staticmethod
    def _tag(text: str, name: str) -> str:
        match = re.search(rf"<{name}>\n(.*?)\n</{name}>", text, re.S)
        return match.group(1) if match else ""


def build_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "fake":
        return FakeLLMProvider()
    if not settings.openai_api_key:
        raise LLMError("No language model API key is configured. Set OPENAI_API_KEY.")
    client = openai.OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.llm_base_url,
        max_retries=0,  # retried in generate(), within the request's time budget
    )
    return OpenAILLMProvider(
        client,
        settings.llm_model,
        timeout=settings.llm_timeout_seconds,
        temperature=settings.llm_temperature,
        response_format=settings.llm_response_format,
    )
