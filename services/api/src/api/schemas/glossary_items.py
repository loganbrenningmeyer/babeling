from pydantic import BaseModel
from datetime import datetime


class GlossaryContextTokenSlice(BaseModel):
    words: list[str]
    spaces: list[str]
    # Page-wide IDs identify the saved words / local IDs paint the highlight within this slice.
    global_word_ids: list[int]
    highlighted_local_word_ids: list[int]
    partner_local_word_ids: list[int] | None = None

class GlossaryContextPair(BaseModel):
    src: GlossaryContextTokenSlice
    tgt: GlossaryContextTokenSlice

class GlossaryContextAlignment(BaseModel):
    sentence: GlossaryContextPair
    paragraph: GlossaryContextPair

class GlossaryDefinitionData(BaseModel):
    sense_key: str | None = None
    # -- Form (clicked word)
    form: str
    pos_form: str | None
    ipa_form: str | None
    # -- Lemma
    lemma: str | None
    pos_lemma: str | None
    ipa_lemma: str | None
    # -- Definition
    gloss: str
    # -- Text
    src_sentence: str
    src_paragraph: str
    tgt_sentence: str
    tgt_paragraph: str
    # -- Tokenized alignment snapshot
    context_alignment: GlossaryContextAlignment
    # -- Text IDs
    document_id: int
    page_id: int
    par_id: int
    sent_id: int
    word_id: int

class GlossaryExample(BaseModel):
    source: str
    target: str

class GlossaryUsageData(BaseModel):
    explanation: str
    examples: list[GlossaryExample]

# -------------------------
# POST: /api/glossary_items
# -------------------------
class GlossarySaveRequest(BaseModel):
    src_lang: str
    tgt_lang: str
    definition: GlossaryDefinitionData
    usage: GlossaryUsageData

class GlossarySaveResponse(BaseModel):
    meaning_id: str
    glossary_item_id: int
    already_exists: bool


# -------------------------
# GET: /api/glossary_items/[glossary_item_id]
# -------------------------
class GlossaryLoadResponse(BaseModel):
    blank_choices: list[str] | None = None
    review_choices: list[str] | None = None
    review_pending: bool = False
    meaning_id: str
    glossary_item_id: int
    document_title: str
    src_lang: str
    tgt_lang: str
    definition: GlossaryDefinitionData
    usage: GlossaryUsageData
    created_at: str

# -------------------------
# GET: /api/glossary_items
# -------------------------
class GlossaryListEntry(GlossaryLoadResponse):
    document_author: str | None
    document_original_lang: str


class GlossaryItemsLoadResponse(BaseModel):
    glossary_items: list[GlossaryListEntry]

# -------------------------
# DELETE: /api/glossary
# -------------------------
class GlossaryDeleteResponse(BaseModel):
    glossary_item_id: int
    ok: bool
