from pydantic import BaseModel


# The caller supplies sentence pairs so inference can keep the translation's boundaries.
class AlignedSentence:
    sent_id: int
    source: str
    target: str

class AlignedParagraph:
    par_id: int
    sentences: list[AlignedSentence]
