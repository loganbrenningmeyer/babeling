def mark_words(
    words: list[str],
    mark_idxs: set[int],
    tag: str,
) -> str:
    # -------------------------
    # Wrap selected words for the annotation prompt
    # -------------------------
    marked = []
    for i, word in enumerate(words):
        if i in mark_idxs:
            marked.append(f"<{tag}>{word}</{tag}>")
        else:
            marked.append(word)

    return marked


def extract_text_group(
    words: list[str], spaces: list[str], group_ids: list[int], group_id: int
) -> str:
    """Rebuild one sentence or paragraph from its words / trailing spaces."""
    out = []
    for i, (word, space) in enumerate(zip(words, spaces)):
        if group_ids[i] == group_id:
            out.append(word + space)
    return "".join(out)
