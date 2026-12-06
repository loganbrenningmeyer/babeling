"""Shared OpenAI Responses request and decoder for live and batch translation."""

import json
from functools import lru_cache

from openai import OpenAI

from babeling_nlp.schemas.translate import (
    TranslationRequestPayload,
    TranslationResponsePayload,
)

MODEL = "gpt-6-luna"


class InvalidTranslationPayload(ValueError):
    """The response could not be placed in the reader's sentence slots."""


class BlankTranslationSlots(InvalidTranslationPayload):
    def __init__(self, draft, missing):
        self.draft = draft
        self.missing = missing
        super().__init__("Nonblank translations required for " + ", ".join(missing))


@lru_cache(maxsize=1)
def client():
    return OpenAI(timeout=150)


def _key(paragraph, sentence):
    return f"p{paragraph.par_id + 1}s{sentence.sent_id + 1}"


def request_body(request: TranslationRequestPayload, prompt: str):
    groups = [{_key(p, s): s.source for s in p.sentences} for p in request.paragraphs]
    properties = {key: {"type": "string"} for group in groups for key in group}
    schema = {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }
    return {
        "model": MODEL,
        "reasoning": {"effort": "low"},
        "store": False,
        "instructions": prompt.strip(),
        "input": json.dumps(groups, ensure_ascii=False, separators=(",", ":")),
        "text": {
            "format": {
                "type": "json_schema",
                "name": "result",
                "strict": True,
                "schema": schema,
            }
        },
    }


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidTranslationPayload("Duplicate sentence key.")
        result[key] = value
    return result


def decode(
    request: TranslationRequestPayload, body: dict
) -> TranslationResponsePayload:
    if body.get("status") != "completed":
        raise InvalidTranslationPayload("Incomplete translation.")
    texts = [
        part["text"]
        for item in body.get("output", [])
        for part in item.get("content", [])
        if part.get("type") == "output_text"
    ]
    try:
        draft = json.loads("".join(texts), object_pairs_hook=_unique_keys)
    except json.JSONDecodeError as exc:
        raise InvalidTranslationPayload("Expected a keyed translation object.") from exc
    expected = {_key(p, s) for p in request.paragraphs for s in p.sentences}
    if not isinstance(draft, dict) or draft.keys() != expected:
        raise InvalidTranslationPayload("Return exactly the supplied sentence keys.")
    missing = [key for key, value in draft.items() if not isinstance(value, str) or not value.strip()]
    if missing:
        raise BlankTranslationSlots(draft, missing)
    return TranslationResponsePayload.model_validate(
        {
            "paragraphs": [
                {
                    "par_id": p.par_id,
                    "sentences": [
                        {"sent_id": s.sent_id, "target": draft[_key(p, s)]}
                        for s in p.sentences
                    ],
                }
                for p in request.paragraphs
            ]
        }
    )


def translate_segmented(request, prompt):
    response = client().responses.create(**request_body(request, prompt))
    return decode(request, response.model_dump(exclude_none=True))
