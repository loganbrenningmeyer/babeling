from pydantic import BaseModel


class AnnotateDomainData(BaseModel):
    words: list[str]
    spaces: list[str]
    sent_ids: list[int]
    par_ids: list[int]

class AnnotateDefinitionData(BaseModel):
    sense_key: str | None = None
    learning_index: int | None = None
    learning_ipa: str | None = None
    # -- Form (clicked word)
    form: str
    pos_form: str
    ipa_form: str
    # -- Lemma
    lemma: str
    pos_lemma: str
    ipa_lemma: str
    # -- Definition
    gloss: str
    # -- Text
    src_sentence: str
    src_paragraph: str
    tgt_sentence: str
    tgt_paragraph: str

class AnnotateExample(BaseModel):
    source: str
    target: str

class AnnotateUsageData(BaseModel):
    explanation: str
    examples: list[AnnotateExample]

class AnnotateRequest(BaseModel):
    src_lang: str
    tgt_lang: str
    src: AnnotateDomainData
    tgt: AnnotateDomainData
    # Source / target refer to the current study direction, which may swap the stored panes.
    tgt_to_src: dict[int, list[int]]
    tgt_idx: int
    selection_ids: list[int] | None = None
    partner_ids: list[int] = []
    dictionary_first: bool = False
    whole_expression: bool = False

class AnnotateResponse(BaseModel):
    definition: AnnotateDefinitionData
    usage: AnnotateUsageData
