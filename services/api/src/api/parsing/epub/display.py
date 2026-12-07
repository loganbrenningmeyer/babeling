"""Extract reader presentation hints without changing canonical alignment text."""
import re
from collections import defaultdict

import tinycss2
from bs4 import BeautifulSoup, NavigableString, Tag

PROPERTIES = {"display", "font-style", "font-weight", "margin-left", "text-align"}
# Support common publisher element/class selectors, including descendant rules.
SELECTOR = re.compile(r"(?:[a-zA-Z][\w-]*)?(?:\.[a-zA-Z_][\w-]*)*")


def declarations(css):
    return {
        item.lower_name: tinycss2.serialize(item.value).strip().lower()
        for item in tinycss2.parse_declaration_list(css)
        if item.type == "declaration" and item.lower_name in PROPERTIES
    }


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
            if not props:
                continue
            for selector in tinycss2.serialize(rule.prelude).strip().split(","):
                parts = selector.strip().split()
                if parts and len(parts) <= 5 and all(SELECTOR.fullmatch(p) for p in parts):
                    specificity = (selector.count("."), sum(p[0] != "." for p in parts))
                    rules.append((specificity, " ".join(parts), props))
    styles = defaultdict(dict)
    for _, selector, props in sorted(rules, key=lambda r: r[0]):
        for el in body.select(selector):
            styles[id(el)].update(props)
    for el in body.select("[style]"):
        styles[id(el)].update(declarations(el["style"]))
    return styles


def block_display(block, text, styles):
    """Runs use the same stripped text nodes and separator as get_text(' ', strip=True)."""
    result = {}
    ancestors = [block, *block.parents]
    verse = any(set(el.get("class", ())) & {"poem", "poetry", "stanza", "verse"} for el in ancestors)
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
            if line is None and (props.get("display") == "block" or parent.name == "div"):
                line = parent
                margin = re.fullmatch(r"(\d+(?:\.\d+)?)em", props.get("margin-left", ""))
                if margin:
                    indent = min(float(margin[1]), 8)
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
        if indent and (not runs or pending_break):
            marks["indent"] = indent
        runs.append({"text": value, **marks})
        pending_break = 0
        previous_line = line
        previous_stanza = stanza
    if any(len(run) > 1 for run in runs) and " ".join(r["text"] for r in runs) == text:
        result["runs"] = runs
    return result or None
