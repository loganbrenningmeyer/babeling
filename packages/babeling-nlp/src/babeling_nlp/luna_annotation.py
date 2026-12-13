"""Generate a dictionary-grounded reader card using Luna Low."""
import json

from openai import pydantic_function_tool
from pydantic_core import from_json

from babeling_nlp.annotation import annotation_input, reader_card
from babeling_nlp.luna_translation import client
from babeling_nlp.schemas.annotate import ExplainDefineOut


class InvalidCard(ValueError):
    """Luna returned an incomplete or unusable card."""


def annotate(*, instructions, src_key, tgt_key, candidates, tgt_word, tgt_lang,
             src_marked_sent, tgt_marked_sent):
    body = request_body(instructions, src_key, tgt_key, candidates, src_marked_sent, tgt_marked_sent)
    response = client().responses.create(**body)
    return decode_card(response, src_key, tgt_key, tgt_word, tgt_lang, candidates)


def request_body(instructions, src_key, tgt_key, candidates, src_marked_sent, tgt_marked_sent):
    schema = pydantic_function_tool(ExplainDefineOut)["function"]["parameters"]
    example = schema["$defs"]["ExplainExample"]
    example["properties"] = {key: {"type": "string"} for key in (tgt_key, src_key)}
    example["required"] = [tgt_key, src_key]
    schema["properties"]["examples"].update(minItems=2, maxItems=2)
    return {
        "model": "gpt-6-luna", "reasoning": {"effort": "low"}, "store": False,
        "instructions": instructions,
        "input": annotation_input(candidates, src_marked_sent, tgt_marked_sent),
        "max_output_tokens": 2000,
        "text": {"format": {"type": "json_schema", "name": "card", "strict": True, "schema": schema}},
    }


def decode_card(response, src_key, tgt_key, tgt_word, tgt_lang, candidates):
    if response.status != "completed":
        raise InvalidCard("Incomplete annotation")
    try:
        data = json.loads(response.output_text)
        if len(data["examples"]) != 2:
            raise InvalidCard("Expected two examples")
        data["examples"] = [
            {"source": example[src_key], "target": example[tgt_key]}
            for example in data["examples"]
        ]
        data.setdefault("learning_form", "")
        card = ExplainDefineOut.model_validate(data)
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidCard("Invalid annotation payload") from exc
    return reader_card(card.model_dump(), tgt_word, tgt_lang, candidates)


def _preview(text, src_key, tgt_key, word):
    # Partial mode drops unfinished strings, including split JSON escape sequences.
    try:
        data = from_json(text, allow_partial=True)
    except ValueError:
        return None
    keys = ("lemma", "pos_lemma", "pos_form", "gloss")
    if not isinstance(data, dict) or not all(isinstance(data.get(k), str) and data[k].strip() for k in keys):
        return None
    definition = dict(form=word, ipa_form="", ipa_lemma="", **{k: data[k] for k in keys})
    result = {"preview": definition}
    explanation = data.get("explanation")
    if isinstance(explanation, str) and explanation.strip():
        examples = []
        for pair in data.get("examples", []):
            if not isinstance(pair, dict) or not all(isinstance(pair.get(k), str) and pair[k].strip()
                                                     for k in (src_key, tgt_key)):
                break
            examples.append({"source": pair[src_key], "target": pair[tgt_key]})
        result["usage"] = {"explanation": explanation, "examples": examples}
    return result


def stream_annotation(*, instructions, src_key, tgt_key, candidates, tgt_word, tgt_lang,
                      src_marked_sent, tgt_marked_sent):
    """Publish complete fields early. Only a decoded completion is a saveable card."""
    body = request_body(instructions, src_key, tgt_key, candidates, src_marked_sent, tgt_marked_sent)
    text = ""
    previous = None
    with client().responses.create(**body, stream=True) as stream:
        for event in stream:
            if event.type == "response.output_text.delta":
                text += event.delta
                if '"' not in event.delta:
                    continue
                preview = _preview(text, src_key, tgt_key, tgt_word)
                if preview and preview != previous:
                    previous = preview
                    yield preview
            elif event.type == "response.completed":
                yield decode_card(event.response, src_key, tgt_key, tgt_word, tgt_lang, candidates)
                return
            elif event.type in ("response.failed", "response.incomplete", "error"):
                raise InvalidCard("Unsuccessful annotation stream")
    raise InvalidCard("Annotation stream ended before completion")
