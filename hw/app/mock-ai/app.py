"""OpenAI-compatible mock sentiment server used by the local compose stack."""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import re
import time
import uuid
from typing import Any

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse


app = FastAPI()


def _messages_text(body: dict[str, Any]) -> str:
    messages = body.get("messages")
    if not isinstance(messages, list) or len(messages) < 2:
        raise HTTPException(status_code=400, detail="messages must contain system and user messages")
    user = messages[1]
    if not isinstance(user, dict) or not isinstance(user.get("content"), str):
        raise HTTPException(status_code=400, detail="messages[1].content must be a string")
    return user["content"]


def _next_fail2_attempt(text: str) -> int:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured")
    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    try:
        with psycopg.connect(database_url, connect_timeout=3) as conn:
            row = conn.execute(
                """INSERT INTO mock_attempts (text_sha256, attempt_count, updated_at)
                   VALUES (%s, 1, now())
                   ON CONFLICT (text_sha256) DO UPDATE
                   SET attempt_count = mock_attempts.attempt_count + 1,
                       updated_at = now()
                   RETURNING attempt_count""",
                (text_hash,),
            ).fetchone()
        return int(row[0])
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="mock attempt store unavailable") from exc


def _response_content(text: str) -> tuple[str, int, list[dict[str, Any]]]:
    match = re.match(r"^\[\[([^:\]]+):(\d{1,3})\]\] ", text)
    if match:
        label = match.group(1)
        confidence = min(100, int(match.group(2)))
    else:
        label, confidence = "neu", 90
    content = json.dumps({"label": label}, ensure_ascii=False)
    # Split the output so only the token overlapping the label carries its
    # confidence. parseAnswer concatenates these token strings to locate it.
    pieces = ['{"', 'label', '": "', label, '"', '}']
    logprob = 0.0 if confidence == 100 else math.log((confidence + 0.5) / 100.0)
    token_logprobs = [
        {"token": piece, "logprob": logprob if index == 3 else 0.0}
        for index, piece in enumerate(pieces)
    ]
    return content, len(pieces), token_logprobs


def _usage(token_count: int) -> dict[str, int]:
    return {"prompt_tokens": 0, "completion_tokens": token_count, "total_tokens": token_count}


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="request body must be JSON") from exc
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="request body must be a JSON object")

    text = _messages_text(body)
    delay_ms = max(0, int(os.environ.get("MOCK_DELAY_MS", "200")))
    if delay_ms:
        await asyncio.sleep(delay_ms / 1000)

    lower_text = text.lower()
    if "poison" in lower_text:
        return JSONResponse(status_code=500, content={"error": {"message": "mock poison"}})
    if "fail2" in lower_text and _next_fail2_attempt(text) <= 2:
        return JSONResponse(status_code=500, content={"error": {"message": "mock fail2"}})

    content, token_count, token_logprobs = _response_content(text)
    if "badjson" in lower_text:  # test marker of our own: HTTP 200 with an answer that is not JSON (BR-G5)
        content = "label: neg"
    model = body.get("model") or "voc"
    completion_id = "chatcmpl-" + uuid.uuid4().hex
    created = int(time.time())

    if body.get("stream") is True:
        include_usage = (body.get("stream_options") or {}).get("include_usage") is True

        async def event_stream():
            for index, item in enumerate(token_logprobs):
                chunk = {
                    "id": completion_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": model,
                    "choices": [{
                        "index": 0,
                        "delta": {"content": item["token"]},
                        "logprobs": {"content": [{
                            "token": item["token"],
                            "logprob": item["logprob"],
                            "bytes": list(item["token"].encode("utf-8")),
                            "top_logprobs": [],
                        }]},
                        "finish_reason": "stop" if index == len(token_logprobs) - 1 else None,
                    }],
                }
                yield "data: " + json.dumps(chunk, ensure_ascii=False, separators=(",", ":")) + "\n\n"
            if include_usage:
                usage_chunk = {
                    "id": completion_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": model,
                    "choices": [],
                    "usage": _usage(token_count),
                }
                yield "data: " + json.dumps(usage_chunk, separators=(",", ":")) + "\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return {
        "id": completion_id,
        "object": "chat.completion",
        "created": created,
        "model": model,
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": content},
            "logprobs": {"content": token_logprobs},
            "finish_reason": "stop",
        }],
        "usage": _usage(token_count),
    }
