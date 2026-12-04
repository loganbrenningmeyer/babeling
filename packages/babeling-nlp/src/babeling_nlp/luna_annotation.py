"""Generate a dictionary-grounded reader card using Luna Low."""
import json

from openai import pydantic_function_tool

from babeling_nlp.annotation import annotation_input, reader_card
from babeling_nlp.luna_translation import client
from babeling_nlp.schemas.annotate import ExplainDefineOut


class InvalidCard(ValueError):
    """Luna returned an incomplete or unusable card."""


def annotate(*, instructions, src_key, tgt_key, candidates, tgt_word, tgt_lang,
             src_marked_sent, tgt_marked_sent):
    schema = pydantic_function_tool(ExplainDefineOut)["function"]["parameters"]
    example = schema["$defs"]["ExplainExample"]
    example["properties"] = {key: {"type": "string"} for key in (tgt_key, src_key)}
    example["required"] = [tgt_key, src_key]
    schema["properties"]["examples"].update(minItems=2, maxItems=2)
    if candidates:
        schema["properties"]["pos_lemma"]["enum"] = sorted({c["pos"] for c in candidates})

    response = client().responses.create(
        model="gpt-6-luna", reasoning={"effort": "low"}, store=False,
        instructions=instructions,
        input=annotation_input(candidates, src_marked_sent, tgt_marked_sent),
        max_output_tokens=2000,
        text={"format": {"type": "json_schema", "name": "card", "strict": True, "schema": schema}},
    )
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
        card = ExplainDefineOut.model_validate(data)
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidCard("Invalid annotation payload") from exc
    return reader_card(card.model_dump(), tgt_word, tgt_lang)
