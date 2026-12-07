"""Extract reader presentation hints without changing canonical alignment text."""
import re
from collections import defaultdict

import tinycss2
from bs4 import BeautifulSoup, NavigableString, Tag

PROPERTIES = {"display", "font-style", "font-weight", "margin-left", "text-align",
              "text-indent", "margin-top", "margin-bottom"}
# Common EPUB selectors, including chapter > h2 + p and p:first-of-type.
NAME = r"[a-zA-Z_][\w-]*"
SIMPLE = rf"(?:{NAME}|\*)?(?:(?:[.#]{NAME})|:(?:first-child|first-of-type))*"
COMPOUND = re.compile(SIMPLE)
LENGTH = re.compile(r"([+-]?(?:\d+(?:\.\d+)?|\.\d+))(em|rem|px|pt|pc|cm|mm|in|ch|ex|%)?")


def declarations(css):
    normal, important = {}, {}
    for item in tinycss2.parse_declaration_list(css):
        if item.type != "declaration":
            continue
        name = item.lower_name
        value = tinycss2.serialize(item.value).strip().lower()
        props = important if item.important else normal
        parts = value.split()
        if name == "margin" and 1 <= len(parts) <= 4:
            props.update({"margin-top": parts[0], "margin-bottom": parts[2] if len(parts) >= 3 else parts[0],
                          "margin-left": parts[3] if len(parts) == 4 else parts[min(1, len(parts) - 1)]})
        elif name == "margin-block" and 1 <= len(parts) <= 2:
            props.update({"margin-top": parts[0], "margin-bottom": parts[-1]})
        elif name in ("margin-block-start", "margin-block-end"):
            props["margin-top" if name.endswith("start") else "margin-bottom"] = value
        elif name in PROPERTIES:
            props[name] = value
    return normal, important


def document_styles(book, doc, body, resolve_src):
    head = BeautifulSoup(doc.content, "xml").find("head")
    sheets = []
    for tag in head.find_all(["link", "style"]) if head else ():
        if tag.name == "style":
            sheets.append(tag.get_text())
        elif "stylesheet" in tag.get("rel", "").split():
            item = book.get_item_with_href(resolve_src(doc.get_name(), tag.get("href", "")))
            if item:
                sheets.append(item.get_content().decode("utf-8", "replace"))
    rules = []
    for sheet in sheets:
        for rule in tinycss2.parse_stylesheet(sheet, skip_comments=True, skip_whitespace=True):
            if rule.type != "qualified-rule":
                continue
            props = declarations(rule.content)
            if not any(props):
                continue
            for selector in tinycss2.serialize(rule.prelude).split(","):
                selector = selector.strip()
                # Validate each compound before passing publisher input to SoupSieve.
                compounds = re.split(r"\s*[+>~]\s*|\s+", selector)
                if not (1 <= len(compounds) <= 5 and all(p and COMPOUND.fullmatch(p) for p in compounds)):
                    continue
                specificity = (selector.count("#"), selector.count(".") + selector.count(":"),
                               sum(bool(re.match(NAME, p)) for p in compounds))
                rules.append((specificity, selector, props))
    styles, overrides = defaultdict(dict), defaultdict(dict)
    for _, selector, (normal, important) in sorted(rules, key=lambda r: r[0]):
        for el in body.select(selector):
            styles[id(el)].update(normal)
            overrides[id(el)].update(important)
    for el in body.select("[style]"):
        normal, important = declarations(el["style"])
        styles[id(el)].update(normal)
        overrides[id(el)].update(important)
    for key, props in overrides.items():
        styles[key].update(props)
    return styles


def css_length(value):
    match = LENGTH.fullmatch(value or "")
    if match and (match[2] or float(match[1]) == 0):
        return float(match[1]), match[2] or "em"
    return None


def paragraph_layout(block, ancestors, styles, verse):
    if block.name not in ("p", "div"):
        return {}
    layout = {}
    for el in ancestors:
        raw = styles.get(id(el), {}).get("text-indent")
        if raw in (None, "inherit", "unset"):
            continue
        length = css_length("0" if raw == "initial" else raw)
        if length:
            value, unit = length
            if value == 0:
                layout["indent"] = "0"
            elif value > 0 and not verse:
                layout["indent"] = "1.25em"
            else:
                layout["indent"] = f"{value:g}{unit}"
        break
    props = styles.get(id(block), {})
    for name, side in (("margin-top", "before"), ("margin-bottom", "after")):
        length = css_length(props.get(name))
        if length:
            value, unit = length
            # Ignore hairline gaps; retain a full paragraph space for visible separation.
            threshold = {"em": .25, "rem": .25, "px": 4, "pt": 3}.get(unit, 0)
            layout[side] = "tight" if value <= threshold else "spaced"
        elif layout.get("indent") == "1.25em" and not verse and name not in props:
            layout[side] = "tight"
    return layout


def block_display(block, text, styles):
    """Runs use the same stripped text nodes and separator as get_text(' ', strip=True)."""
    result = {}
    ancestors = [block, *block.parents]
    verse = any(set(el.get("class", ())) & {"poem", "poetry", "stanza", "verse"} for el in ancestors)
    paragraph = paragraph_layout(block, ancestors, styles, verse)
    if paragraph:
        result["paragraph"] = paragraph
    if verse:
        result["verse"] = True
    for el in ancestors:
        align = styles.get(id(el), {}).get("text-align") or el.get("align")
        if align in ("center", "right", "left", "justify"):
            result["align"] = align
            break

    runs = []
    pending_break = 0
    previous_line = None
    previous_stanza = None
    for node in block.descendants:
        if isinstance(node, Tag):
            if node.name == "br":
                pending_break = min(2, pending_break + 1)
            continue
        if type(node) is not NavigableString or not (value := " ".join(str(node).split())):
            continue
        marks = {}
        line = None
        stanza = None
        font_style = font_weight = None
        indent = 0
        for parent in node.parents:
            props = styles.get(id(parent), {})
            if font_style is None:
                font_style = props.get("font-style") or ("italic" if parent.name in ("i", "em") else None)
            if font_weight is None:
                font_weight = props.get("font-weight") or ("bold" if parent.name in ("b", "strong") else None)
            if stanza is None and "stanza" in parent.get("class", ()):
                stanza = parent
            if line is None and (props.get("display") == "block" or parent.name == "div"
                                 or (verse and parent.name == "p")):
                line = parent
                margin = css_length(props.get("margin-left"))
                if margin and margin[0] > 0 and (margin[1] == "em" or verse):
                    indent = min(margin[0], 8) if margin[1] == "em" else f"{margin[0]:g}{margin[1]}"
        if font_style in ("italic", "oblique"):
            marks["italic"] = True
        if font_weight in ("bold", "bolder", "600", "700", "800", "900"):
            marks["bold"] = True
        if runs and stanza is not previous_stanza:
            pending_break = 2
        if runs and line is not previous_line:
            pending_break = max(1, pending_break)
        if pending_break and runs:
            marks["breaks"] = pending_break
        if verse and line is not None and line is not block and (not runs or pending_break):
            raw = styles.get(id(line), {}).get("text-indent")
            length = css_length(raw)
            if length and length[0] != 0:
                marks["lineIndent"] = raw
        if indent and (not runs or pending_break):
            marks["indent"] = indent
        runs.append({"text": value, **marks})
        pending_break = 0
        previous_line = line
        previous_stanza = stanza
    if any(len(run) > 1 for run in runs) and " ".join(r["text"] for r in runs) == text:
        result["runs"] = runs
    return result or None
