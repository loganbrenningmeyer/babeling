from pydantic import BaseModel


class ExplainExample(BaseModel):
    source: str
    target: str


# Gemini returns a selected lemma / pronunciation and an explanation in context.
class ExplainDefineOut(BaseModel):
    sense_id: str
    learning_form: str
    lemma: str
    pos_lemma: str
    pos_form: str
    gloss: str
    ipa_form: str
    ipa_lemma: str
    explanation: str
    examples: list[ExplainExample]
