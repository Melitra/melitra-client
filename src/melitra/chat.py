"""Conversation transport and lifecycle for the Python SDK."""

from __future__ import annotations

import math
import os
import re
import time
from dataclasses import dataclass
from threading import Lock
from types import TracebackType
from typing import Literal
from urllib.parse import urlsplit

import httpx

from .response_style import MAX_PROMPT_CHARS, style_prompt

DEFAULT_URL = "https://api.melitra.com"


class MelitraError(Exception):
    """A failed request. Generation is never automatically retried."""

    def __init__(
        self, message: str, *, status_code: int | None = None, retry_after: str | None = None
    ):
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


@dataclass(frozen=True)
class Response:
    text: str
    request_id: str | None
    model: str | None
    configuration_version: str | None
    conversation_id: str | None = None
    release_id: str | None = None
    multi_id: str | None = None
    revision_id: str | None = None


class _ChatClient:
    def __init__(
        self,
        name: str,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 120,
        variant: Literal["multi", "amp", "vanilla"] = "multi",
        saved_id: str | None = None,
    ):
        if variant == "amp":
            variant = "multi"
        if variant not in ("multi", "vanilla"):
            raise ValueError("variant must be multi or vanilla.")
        self._variant = variant
        key = api_key if api_key is not None else os.environ.get("MELITRA_API_KEY", "")
        if not isinstance(name, str) or not name.strip() or len(name) > 100:
            raise ValueError("Provide a Multi name or ID.")
        if saved_id is None and (
            not isinstance(key, str) or not key.strip() or any(c.isspace() for c in key)
        ):
            raise ValueError("Provide api_key or set MELITRA_API_KEY.")
        url = (
            DEFAULT_URL
            if saved_id is not None
            else (
                base_url
                if base_url is not None
                else os.environ.get("MELITRA_BASE_URL", DEFAULT_URL)
            )
        ).rstrip("/")
        parsed = urlsplit(url)
        if (
            parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path
            or not parsed.hostname
            or not (
                parsed.scheme == "https"
                or parsed.scheme == "http"
                and parsed.hostname in ("localhost", "127.0.0.1", "::1")
            )
        ):
            raise ValueError("Use an HTTPS service origin (HTTP is allowed on localhost).")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a positive number of seconds.")
        self._saved_id = saved_id
        self._timeout = timeout
        self._saved_session = None
        self._name = name
        self._http = (
            None
            if saved_id is not None
            else httpx.Client(
                base_url=url,
                headers={"Authorization": "Bearer " + key},
                timeout=timeout,
                follow_redirects=False,
            )
        )
        self._messages: list[dict[str, str]] = []
        self._conversation_id: str | None = None
        self._lock = Lock()
        self._closed = False
        self.last_job_id: str | None = None

    @property
    def _client(self):
        if self._http is None:
            raise MelitraError(
                "This operation requires a developer API key. Pass api_key explicitly."
            )
        return self._http

    def _ask_saved(self, prompt: str) -> Response:
        from hashlib import sha256
        from uuid import uuid4
        from . import share
        from .session import conversation_prompt
        from .events import listener

        context = listener.set(lambda event: None)
        try:
            token = share.saved_credential(self._saved_id)
            principal = sha256(token.encode()).digest()
            if self._saved_session is None:
                self._saved_session = (principal, uuid4().hex, None)
            previous, session_id, multi_id = self._saved_session
            if principal != previous:
                raise MelitraError("Saved access changed. Start a new Multi conversation.")
            question = conversation_prompt(prompt, self._messages)
            if len(question) > MAX_PROMPT_CHARS:
                raise MelitraError("Conversation limit reached. Start a new Multi conversation.")
            result = share.invoke(
                self._saved_id,
                style_prompt(question, prompt),
                token,
                timeout=self._timeout,
                session_id=session_id,
                multi_id=multi_id,
            )
        except (OSError, RuntimeError, ValueError) as error:
            raise MelitraError(
                str(error), status_code=getattr(error, "status_code", None)
            ) from error
        finally:
            listener.reset(context)
        self._messages.extend(
            [
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": result["response"]},
            ]
        )
        return Response(
            text=result["response"],
            request_id=result.get("request_id"),
            model=result.get("model"),
            configuration_version=result.get("configuration_version"),
            conversation_id=result.get("conversation_id"),
            release_id=result.get("release_id"),
            multi_id=result.get("multi_id", multi_id),
            revision_id=result.get("revision_id"),
        )

    def ask(self, prompt: str) -> Response:
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 100000:
            raise ValueError("Provide a nonempty prompt of at most 100000 characters.")
        if not self._lock.acquire(blocking=False):
            raise MelitraError("Wait for the current ask to finish before using this Multi again.")
        try:
            if self._closed:
                raise MelitraError("This Multi is closed. Create a new Multi.")
            if self._saved_id is not None:
                return self._ask_saved(prompt)
            messages = [
                *(self._messages if self._variant == "multi" else []),
                {"role": "user", "content": prompt},
            ]
            if len(messages) > 100 or sum(len(m["content"]) for m in messages) > 100000:
                raise MelitraError("Conversation limit reached. Create a new Multi.")
            outbound = messages
            if self._variant == "multi":
                remaining = 100_000 - sum(len(m["content"]) for m in self._messages)
                outbound = [
                    *self._messages,
                    {"role": "user", "content": style_prompt(prompt, limit=remaining)},
                ]
            payload: dict[str, object] = {
                "configuration": self._name,
                "messages": outbound,
                "variant": self._variant,
            }
            if self._variant == "multi" and self._conversation_id is not None:
                payload["conversation_id"] = self._conversation_id
            try:
                result = self._client.post("/v1/chat", json=payload)
            except httpx.HTTPError:
                raise MelitraError(
                    "Could not complete the request. It may have consumed allowance; no automatic retry was made."
                ) from None
            if result.status_code == 202:
                queued_result = self._wait_for_job(result)
                result = httpx.Response(200, json=queued_result)
            if result.status_code != 200:
                raise MelitraError(
                    f"Melitra returned HTTP {result.status_code}. Check your key, Multi access, and allowance in Develop.",
                    status_code=result.status_code,
                    retry_after=result.headers.get("Retry-After"),
                )
            try:
                data = result.json()
                if not isinstance(data, dict) or any(
                    not isinstance(data.get(k), str) or not data[k]
                    for k in ("response", "request_id", "model", "configuration_version")
                ):
                    raise ValueError
                if any(
                    data.get(k) is not None and (not isinstance(data[k], str) or not data[k])
                    for k in ("conversation_id", "release_id")
                ):
                    raise ValueError
                if (
                    self._conversation_id is not None
                    and data.get("conversation_id") != self._conversation_id
                ):
                    raise ValueError
                response = Response(
                    text=data["response"],
                    request_id=data["request_id"],
                    model=data["model"],
                    configuration_version=data["configuration_version"],
                    conversation_id=data.get("conversation_id"),
                    release_id=data.get("release_id"),
                    multi_id=data.get("multi_id"),
                    revision_id=data.get("revision_id"),
                )
            except (ValueError, TypeError):
                raise MelitraError(
                    "The service returned an invalid response; conversation history was not changed."
                ) from None
            if self._variant == "multi":
                self._messages = [*messages, {"role": "assistant", "content": response.text}]
                self._conversation_id = response.conversation_id
            return response
        finally:
            self._lock.release()

    def get_job(self, job_id: str) -> dict[str, object]:
        if not re.fullmatch("[a-f0-9]{32}", job_id):
            raise ValueError("Invalid request identifier")
        try:
            response = self._client.get("/v1/jobs/" + job_id)
        except httpx.HTTPError:
            raise MelitraError(
                "Request status is unavailable; do not resubmit accepted work.",
                retry_after=None,
            ) from None
        if response.status_code != 200:
            raise MelitraError(
                "Request status is unavailable; do not resubmit accepted work.",
                status_code=response.status_code,
                retry_after=response.headers.get("Retry-After"),
            )
        try:
            result = response.json()
        except ValueError:
            raise MelitraError("Invalid request status; do not resubmit accepted work.") from None
        if (
            not isinstance(result, dict)
            or result.get("job_id") != job_id
            or not isinstance(result.get("status"), str)
            or not result["status"]
        ):
            raise MelitraError("Invalid request status; do not resubmit accepted work.")
        return result

    def _wait_for_job(self, response: httpx.Response) -> dict[str, object]:
        self.last_job_id = None
        try:
            job = response.json()
        except ValueError:
            raise MelitraError("Invalid accepted request; do not resubmit accepted work.") from None
        if (
            not isinstance(job, dict)
            or not isinstance(job.get("job_id"), str)
            or not re.fullmatch("[a-f0-9]{32}", job["job_id"])
            or not isinstance(job.get("status"), str)
            or not job["status"]
        ):
            raise MelitraError("Invalid accepted request; do not resubmit accepted work.")
        self.last_job_id = job["job_id"]
        deadline = time.monotonic() + 3600
        while time.monotonic() < deadline:
            status = job.get("status")
            if status == "completed":
                if not isinstance(job.get("result"), dict):
                    try:
                        job = self.get_job(self.last_job_id)
                    except MelitraError as error:
                        raise MelitraError(
                            "The completed result is unavailable; do not resubmit accepted work.",
                            status_code=error.status_code,
                            retry_after=error.retry_after,
                        ) from None
                result = job.get("result")
                if not isinstance(result, dict):
                    raise MelitraError(
                        "The completed result is unavailable; do not resubmit accepted work."
                    )
                return result
            if status in ("failed", "cancelled", "expired", "uncertain"):
                raise MelitraError(str(job.get("error", "The request did not complete.")))
            if status not in ("queued", "waiting", "preparing", "running"):
                raise MelitraError("Invalid request status; do not resubmit accepted work.")
            time.sleep(3)
            job = self.get_job(self.last_job_id)
        raise MelitraError(
            "Request is still pending. Use last_job_id to retrieve its status; do not resubmit."
        )

    def close(self) -> None:
        with self._lock:
            if self._http is not None:
                self._http.close()
            self._messages.clear()
            self._closed = True

    def __enter__(self) -> _ChatClient:
        if self._closed:
            raise MelitraError("This Multi is closed. Create a new Multi.")
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
