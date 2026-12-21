from pydantic import BaseModel, ConfigDict, Field


class _AlignmentFields(BaseModel):
    # The alignment API returns snake_case. Saved reader pages use camelCase.
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class AlignDomainDataPayload(_AlignmentFields):
    # These arrays share a pane-local word index / spaces hold each word's trailing separator.
    words: list[str]
    spaces: list[str]
    sent_ids: list[int] = Field(validation_alias="sentIds", serialization_alias="sentIds")
    par_ids: list[int] = Field(validation_alias="parIds", serialization_alias="parIds")
    sent_to_par_ids: dict[int, int] = Field(validation_alias="sentToParIds", serialization_alias="sentToParIds")
    sent_to_word_ids: dict[int, list[int]] = Field(validation_alias="sentToWordIds", serialization_alias="sentToWordIds")
    par_to_sent_ids: dict[int, list[int]] = Field(validation_alias="parToSentIds", serialization_alias="parToSentIds")
    par_to_word_ids: dict[int, list[int]] = Field(validation_alias="parToWordIds", serialization_alias="parToWordIds")


class AlignMapsPayload(_AlignmentFields):
    src_to_tgt: dict[int, list[int]] = Field(validation_alias="srcToTgt", serialization_alias="srcToTgt")
    tgt_to_src: dict[int, list[int]] = Field(validation_alias="tgtToSrc", serialization_alias="tgtToSrc")


class AlignRequestSentence(BaseModel):
    sent_id: int
    source_gap: str | None = Field(default=None, pattern=r"^\s*$")
    source: str
    target: str


class AlignRequestParagraph(BaseModel):
    par_id: int
    sentences: list[AlignRequestSentence]


class AlignRequest(BaseModel):
    paragraphs: list[AlignRequestParagraph]
    src_lang: str
    tgt_lang: str

    @property
    def selective_reverse(self) -> bool:
        return "en" in (self.src_lang, self.tgt_lang) and self.src_lang != self.tgt_lang


class AlignResponse(BaseModel):
    src: AlignDomainDataPayload
    tgt: AlignDomainDataPayload
    align: AlignMapsPayload
    reader_alignment_version: int = Field(
        default=0, validation_alias="readerAlignmentVersion", serialization_alias="readerAlignmentVersion"
    )

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ModelAlignment(BaseModel):
    """Internal model output, including evidence used only by the API."""

    src: AlignDomainDataPayload
    tgt: AlignDomainDataPayload
    align: AlignMapsPayload
    reader_model: str | None = None
    # Blank target index -> candidate source index -> whether it was a top forward match.
    reverse_candidates: dict[int, dict[int, bool]] | None = None
