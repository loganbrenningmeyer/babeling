"""Find ambiguous quotation boundaries for bilingual review."""

import re


QUOTES = {'pt': [('“','”'), ('«','»')], 'ja': [('「','」'), ('“','”')], 'ko': [('“','”'), ('「','」')],
          'ar': [('«','»'), ('“','”')],
          'en': [('“','”')], 'de': [('»','«'), ('„','“')], 'fr': [('«','»')],
          'it': [('«','»'), ('“','”')], 'es': [('«','»'), ('“','”')]}
SUBJECT = {"pt": "eu|ele|ela|eles|elas|nós", "ja": "彼は|彼女は|私は", "ko": "그는|그녀는|나는", "ar": "هو|هي|أنا|نحن",
           "en": "I|he|she|they|we", "de": "ich|er|sie|wir",
           "es": "yo|él|ella|ellos|ellas", "it": "io|lui|lei|loro",
           "fr": "je|il|elle|ils|elles"}
REPORTING_VERB = {
    'pt': r'gritou|disse|perguntou|respondeu|replicou|sussurrou|exclamou',
    'ar': r'قالت?|سأل[ت]?|أجاب[ت]?|صاح[ت]?|همس[ت]?',
    'ko': r'(?:라고\s*)?(?:말했다|물었다|대답했다|외쳤다|했다)',
    'ja': r'と?(?:言った|聞いた|答えた|叫んだ|尋ねた|つぶやいた)',
    'en': r'cried|said|asked|answered|replied|shouted|whispered',
    'fr': r"s[’']écria|dit|demanda|répondit|murmura",
    'de': r'fragte|sagte|rief|antwortete|flüsterte',
    'es': r'gritó|dijo|preguntó|respondió|contestó|susurró',
    'it': r'gridò|disse|domandò|chiese|rispose|sussurrò',
}
TERMINAL = " \t\n.,!?;:…。！？、؟،؛"


def quote_end_candidates(lines, lang):
    """Only inspect a named, open quote in mid-paragraph. Ignore straight quotes
    and dash-only dialogue, whose endpoints are ambiguous."""
    candidates = {}
    delimiters = dict(QUOTES[lang])
    stack = []
    for i, line in enumerate(lines[:-1]):
        closed = False
        for ch in line:
            if stack and ch == stack[-1]:
                stack.pop()
                closed = not stack
            elif ch in delimiters:
                stack.append(delimiters[ch])
                closed = False
        if closed and not stack and line.rstrip(TERMINAL).endswith(tuple(delimiters.values())):
            candidates[i] = True
    return candidates


def inner_only_rendering(source, target, src, tgt):
    """Recognize an embedded turn when only that layer has target quotation marks."""
    if not source or not target:
        return False
    source_marks = nested_delimiters(source[0], src)
    target_outer = leading_pair(target[0], tgt)
    dash = target[0].lstrip().startswith("—")
    if dash:
        outer = leading_pair(source[0], src)
        if not outer or not source[0].lstrip().startswith(outer[0]):
            return False
        inner = next((pair for pair in inner_pairs(src, outer) if pair[0] in "".join(source)), None)
        source_marks = (outer, inner) if inner else None
        target_outer = next((pair for pair in QUOTES[tgt] if pair[0] in "".join(target)), None)
    if not source_marks or not target_outer or nested_delimiters(target[0], tgt):
        return False
    if any(o in "".join(target) for o, _ in inner_pairs(tgt, target_outer)):
        return False
    events = nested_quote_events(source, *source_marks)
    if sum(row.count("outer_open") for row in events) != 1:
        return False
    if sum(row.count("outer_close") for row in events) > int(dash):
        return False
    stack = 0
    for row, line in zip(events, target, strict=True):
        expected = []
        for event in row:
            if event == "inner_open":
                if stack:
                    return False
                stack = 1
                expected.append(target_outer[0])
            elif event == "inner_close":
                if not stack:
                    return False
                stack = 0
                expected.append(target_outer[1])
        if [ch for ch in line if ch in target_outer] != expected:
            return False
    return stack == 0


def early_closes(source, target, src, tgt):
    if src not in QUOTES or tgt not in QUOTES:
        return set()
    if inner_only_rendering(source, target, src, tgt):
        return set()
    candidates = set()
    for i in quote_end_candidates(target, tgt):
        following = target[i+1].lstrip()
        if following.startswith(tuple(mark for mark, _ in QUOTES[tgt])):
            continue
        if re.match(r"^(?:(?:" + SUBJECT[src] + r")\s+)?(?:" + REPORTING_VERB[src] + r")\b",
                    source[i+1].lstrip(" “'‘’”«»„"), re.I):
            continue
        if any(source[i+1].lstrip().startswith(c) for _, c in QUOTES[src]):
            continue
        prefix = ''.join(source[:i+1])
        if (not any(close in source[i] for _, close in QUOTES[src])
                and any(prefix.count(opening) > prefix.count(close) for opening, close in QUOTES[src])):
            candidates.add(i)
    return candidates


def quote_candidates(request, edition, src, tgt):
    result = {}
    for p, q in zip(request.paragraphs, edition.paragraphs, strict=True):
        source = [s.source for s in p.sentences]
        target = [s.target for s in q.sentences]
        for index in sorted(early_closes(source, target, src, tgt)):
            result.setdefault(p.par_id, []).append(
                (f'p{p.par_id+1}s{p.sentences[index].sent_id+1}',
                 f'p{p.par_id+1}s{p.sentences[index+1].sent_id+1}')
            )
    return result


def depths(lines, opening, closing):
    """Net nesting at each aligned boundary, relative to this explicit opening."""
    depth = 0
    result = []
    for line in lines:
        depth += line.count(opening) - line.count(closing)
        result.append(depth)
    return result


def leading_pair(line, lang):
    for pair in QUOTES.get(lang, ()):
        if line.lstrip().startswith(pair[0]):
            return pair
        # An introductory clause ending with a colon can anchor the same
        # explicit speech in both languages (e.g. "He said to himself: …").
        intro, colon, speech = line.partition("：" if "：" in line else ":")
        if colon and not any(mark in intro for marks in QUOTES[lang] for mark in marks) and speech.lstrip().startswith(pair[0]):
            return pair
    return None


def remove_outer_close(line, closing):
    # French often has a nonbreaking space inside the guillemet.
    match = re.search(r'[ \u00a0\u202f]*' + re.escape(closing) + r'(?=[.!?,…。！？、؟،]*\s*$)', line)
    if match:
        return line[:match.start()] + line[match.end():]
    return None


def dash_embedded_closer(source, target, src, tgt, pair):
    """Check inner punctuation independently from a dash-led enclosing voice."""
    for inner in inner_pairs(src, pair):
        rows = nested_quote_events(source, pair, inner)
        if sum(r.count("outer_open") for r in rows) != 1 or sum(r.count("outer_close") for r in rows) != 1:
            continue
        if not any("inner_open" in r for r in rows):
            continue
        for left, right in QUOTES[tgt]:
            suspect = None
            for i, row in enumerate(rows):
                expected = [left if e == "inner_open" else right for e in row if e.startswith("inner_")]
                if "outer_close" in row:
                    if row[-1] != "outer_close" or not source[i].rstrip().endswith(pair[1]):
                        break
                    expected.append(right)
                    suspect = i
                if [c for c in target[i] if c in (left, right)] != expected:
                    break
            else:
                if suspect is not None:
                    text = remove_outer_close(target[suspect], right)
                    if text is not None:
                        return {suspect: text}
    return {}


def dash_turn_patch(source, target, src, tgt):
    """A complete explicitly opened speech rendered with dashes cannot close an unopened guillemet."""
    if not source or not target[0].lstrip().startswith("—"):
        return {}
    pair = leading_pair(source[0], src)
    if not pair or not source[0].lstrip().startswith(pair[0]):
        return {}
    embedded = dash_embedded_closer(source, target, src, tgt, pair)
    if embedded:
        return embedded
    if not source[-1].rstrip().endswith(pair[1]) or (len(source) > 1 and "".join(source).count(pair[0]) < 2):
        return {}
    balance = depths(source, *pair)
    if balance[-1] or any(d not in (0, 1) for d in balance):
        return {}
    if any(o in "".join(source) for o, _ in inner_pairs(src, pair)):
        return {}
    rendered = "".join(target)
    if any(o in rendered for o, _ in QUOTES[tgt]):
        return {}
    surplus = {c for _, c in QUOTES[tgt] if c in rendered}
    if len(surplus) != 1:
        return {}
    close = surplus.pop()
    edits = {}
    for i, line in enumerate(target):
        if close in line:
            revised = remove_outer_close(line, close)
            if revised is None or close in revised:
                return {}
            edits[i] = revised
        # A fresh quote after an attributed turn resumes the dialogue.
        if (i and balance[i-1] == 0 and source[i].lstrip().startswith(pair[0])
                and not line.lstrip().startswith("—")):
            edits[i] = "—" + edits.get(i, line).lstrip()
    return edits


def dash_dialogue_closer(source, target, src, tgt):
    """A self-contained quoted turn rendered with a Spanish dialogue dash needs no guillemet."""
    if len(source) < 2:
        return {}
    # Require a complete first utterance plus attribution, followed by a new,
    # self-contained utterance. A page continuing an outer quote lacks this anchor.
    pair = leading_pair(source[0], src)
    closing = next((c for _, c in QUOTES[tgt] if target[-1].rstrip().endswith(c)), None)
    if not pair or not closing:
        return {}
    opening, end = pair
    if not re.match(r"^\s*" + opening + "[^" + opening + end + "]+" + end + r"\s+\w", source[0]) or not source[1].lstrip().startswith(opening):
        return {}
    if not all(t.lstrip().startswith("—") for t in target[:2]):
        return {}
    if not source[-1].rstrip().endswith(end) or not target[-1].rstrip().endswith(closing):
        return {}
    joined = "".join(source)
    rendered = "".join(target)
    if (joined.count(opening) != 2 or joined.count(end) != 2
            or rendered.count(closing) != 1 or any(c in rendered for pair in QUOTES[tgt] for c in pair if c != closing)):
        return {}
    return {len(target)-1: target[-1].rstrip()[:-1].rstrip()}


def nested_quote_events(lines, outer, inner):
    """Map explicit marks to their roles so different typographic conventions can agree."""
    roles = {outer[0]: "outer_open", outer[1]: "outer_close",
             inner[0]: "inner_open", inner[1]: "inner_close"}
    events = []
    for line in lines:
        row = []
        for i, char in enumerate(line):
            if char not in roles:
                continue
            if char == "’" and 0 < i < len(line)-1 and line[i-1].isalnum() and line[i+1].isalnum():
                continue  # Charlotte’s, l’aria, …
            row.append(roles[char])
        events.append(row)
    return events


def nested_delimiters(line, lang):
    text = line.lstrip()
    for outer in QUOTES.get(lang, ()):
        if text.startswith(outer[0]):
            rest = text[1:].lstrip()
            for inner in inner_pairs(lang, outer):
                if len(set(outer + inner)) == 4 and rest.startswith(inner[0]):
                    return outer, inner
    return None


def nested_outer_close_patch(source, target, src, tgt):
    """Remove one surplus outer closer only if the complete nested structure then matches."""
    if not source or not target:
        return {}
    source_marks = nested_delimiters(source[0], src)
    target_marks = nested_delimiters(target[0], tgt)
    if not source_marks or not target_marks:
        return {}
    source_events = nested_quote_events(source, *source_marks)
    target_events = nested_quote_events(target, *target_marks)
    allowed = {0: {"outer_open": 1}, 1: {"inner_open": 2, "outer_close": 0}, 2: {"inner_close": 1}}
    depth = 0
    suspect = None
    for i, (left, right) in enumerate(zip(source_events, target_events, strict=True)):
        for mark in left:
            if mark not in allowed[depth]:
                return {}
            depth = allowed[depth][mark]
        if right == left:
            continue
        if (suspect is not None or depth != 1 or not left or left[-1] != "inner_close"
                or right != left + ["outer_close"] or i == len(source_events)-1):
            return {}
        suspect = i
    if depth or suspect is None:
        return {}
    outer, inner = target_marks
    # Edit only the outer mark adjacent to the explicit inner closer at the line end.
    ending = re.escape(inner[1]) + r"\s*" + re.escape(outer[1]) + r"[.!?,…。！？、؟،]*\s*$"
    if not re.search(ending, target[suspect]):
        return {}
    revised = remove_outer_close(target[suspect], outer[1])
    return {suspect: revised} if revised is not None else {}


INNER = {"pt": ("‘", "’"), "ar": ("“", "”"), "ja": ("『", "』"), "ko": ("‘", "’"),
         "en": ("‘", "’"), "de": ("‚", "‘"), "fr": ("“", "”"),
         "it": ("“", "”"), "es": ("“", "”")}
FIRST_PERSON = {"pt": "eu|me|meu|minha|mim", "ja": "私|僕|俺", "ar": "أنا|لي|عندي", "ko": "나|내|저|제",
                "en": "I|me|my", "fr": "je|j|moi|mon|ma", "de": "ich|mich|mein",
                "es": "yo|me|mi", "it": "io|mi|mio|mia"}


def inner_pairs(lang, outer):
    preferred = ("›", "‹") if outer == ("»", "«") else INNER[lang]
    return [pair for pair in dict.fromkeys([preferred, ("‘", "’"), *QUOTES[lang]])
            if not set(pair).intersection(outer)]


QUOTE_DEPTH = {"outer_open": (0, 1), "inner_open": (1, 2),
               "inner_close": (2, 1), "outer_close": (1, 0)}


def mapped_span_patch(source, target, src, tgt, continuation="", previous=""):
    """Require a unique edit supported by the complete aligned quote-event sequence."""
    if not source or not target:
        return {}
    left, right = leading_pair(source[0], src), leading_pair(target[0], tgt)
    if not left or not right or not source[0].lstrip().startswith(left[0]) or not target[0].lstrip().startswith(right[0]):
        return {}
    inner = next((pair for pair in inner_pairs(src, left) if pair[0] in "".join(source)), None)
    if not inner:
        return {}
    rows = nested_quote_events(source, left, inner)
    targets = inner_pairs(tgt, right)
    depth = 0
    corrected = {}
    anomaly = None
    closer = None
    for i, (events, line) in enumerate(zip(rows, target, strict=True)):
        # An unpaired trailing apostrophe (e.g. lovers’ vows) is lexical.
        expected = []
        for event in events:
            if event == "inner_close" and inner[1] == "’" and depth != 2:
                continue
            required, after = QUOTE_DEPTH[event]
            if depth != required or (event == "outer_open" and (i or expected)):
                return {}
            depth = after
            expected.append(event)
        marks = set(right).union(*targets)
        pos = [(j, c) for j, c in enumerate(line) if c in marks and not (
            c == "’" and 0 < j < len(line)-1 and line[j-1].isalnum() and line[j+1].isalnum())]
        revised = list(line)
        if i == 0 and expected[:2] == ["outer_open", "inner_open"] and len(pos)+1 == len(expected):
            expected = expected[1:]
            anomaly = "missing"
        elif len(pos) == len(expected)+1 and depth == 1 and i < len(source)-1 and anomaly is None:
            j, mark = pos.pop()
            if mark != right[1] or remove_outer_close(line, mark) is None:
                return {}
            revised[j] = ""
            for k in range(j-1, -1, -1):
                if not line[k].isspace():
                    break
                revised[k] = ""
            anomaly = "extra"
        if len(expected) != len(pos):
            return {}
        for event, (j, mark) in zip(expected, pos):
            if event == "inner_open":
                pair = next((pair for pair in [right, *targets] if mark == pair[0]), None)
                if not pair:
                    return {}
                closer = pair[1]
                if pair == right:
                    revised[j] = targets[0][0]
            elif event == "inner_close":
                if mark != closer:
                    return {}
                if closer == right[1]:
                    revised[j] = targets[0][1]
            elif mark != (right[1] if event == "outer_close" else right[0]):
                return {}
        if i == 0 and anomaly == "missing":
            j = next(j for j, c in enumerate(line) if not c.isspace())
            revised[j] = right[0] + ("\u00a0" if tgt == "fr" and right[0] == "«" else "") + revised[j]
        text = "".join(revised)
        if text != line:
            corrected[i] = text
    if not anomaly:
        return {}
    if depth == 0 and source[-1].rstrip().endswith(left[1]) and target[-1].rstrip().endswith(right[1]):
        return corrected
    if (depth == 1 and anomaly == "extra" and previous.lstrip().startswith(left[0])
            and previous.count(left[0]) == previous.count(left[1])+1
            and inner[0] in source[0] and left[1] not in "".join(source)
            and continuation.lstrip().startswith(left[0])):
        return corrected
    pronoun = r"\b(?:" + FIRST_PERSON[src] + r")\b"
    if (depth == 1 and anomaly == "extra" and continuation.lstrip().startswith(left[0])
            and left[1] not in continuation and re.search(pronoun, continuation, re.I)
            and any(re.search(pronoun, line, re.I) for line in source[2:])):
        return corrected
    return {}


def explicit_scope_patch(source, target, src, tgt, continuation="", previous=""):
    """Propose edits only when explicit outer marks explain the entire span."""
    nested = mapped_span_patch(source, target, src, tgt, continuation, previous) or nested_outer_close_patch(source, target, src, tgt)
    if nested:
        return nested
    candidates = early_closes(source, target, src, tgt)
    for boundary in sorted(candidates):
        following = boundary + 1
        while following < len(source) and source[following].strip() in ("¡", "¿") and not any(c.isalpha() for c in target[following]):
            following += 1
        if following == len(source):
            continue
        if any(re.match(r"(?:" + REPORTING_VERB[lang] + r")\b", line.lstrip(), re.I)
               for lang, line in ((src, source[following]), (tgt, target[following]))):
            continue
        if source[following].lstrip()[:1].islower() or target[following].lstrip()[:1].islower():
            continue
        if not any(ch.isalpha() for ch in source[following]):
            continue
        for start in range(boundary, -1, -1):
            left = leading_pair(source[start], src)
            right = leading_pair(target[start], tgt)
            if not left or not right:
                continue
            source_depth = depths(source[start:], *left)
            offset = boundary - start
            if any(d < 1 for d in source_depth[:offset+1]):
                break
            # A quote immediately before narration in the next slot can move
            # backward across the split without changing any spoken words.
            if source[following].lstrip().startswith(left[1]):
                break
            # An inner speaker may be the only voice explicitly quoted in the
            # target. Require evidence of both layers before editing an outer mark.
            inner = any(o in "".join(source[start:boundary+1]) for o, _ in inner_pairs(src, left))
            if inner and source_depth[-1] != 0 and any(
                re.search(re.escape(c) + r"\s*" + re.escape(right[1]) + r"[.!?…]*\s*$", target[boundary])
                for _, c in inner_pairs(tgt, right)
            ):
                break
            if inner and not any(
                o != right[0] and o in target[start] and c in ''.join(target[start:boundary+1])
                for o, c in inner_pairs(tgt, right)
            ):
                break
            end = next((j for j, d in enumerate(source_depth) if d == 0), len(source_depth)-1)
            trial = list(target[start:start+end+1])
            revised = remove_outer_close(trial[offset], right[1])
            if revised is None:
                break
            trial[offset] = revised
            expected = source_depth[:end+1]
            if depths(trial, *right) != expected:
                # The early closer may have been moved, rather than duplicated.
                if (expected[-1] != 0 or end == offset or not source[start+end].rstrip().endswith(left[1])
                        or depths(trial, *right) != expected[:-1] + [1]):
                    break
                trial[-1] = trial[-1].rstrip() + ('\u00a0' if tgt == 'fr' else '') + right[1]
            if depths(trial, *right) == expected:
                return {start+j: v for j, v in enumerate(trial) if v != target[start+j]}
            break
    return dash_dialogue_closer(source, target, src, tgt) or dash_turn_patch(source, target, src, tgt)


def doubled_attribution_close(source, target, src, tgt):
    """Two adjacent closers around one explicit utterance and its speech tag."""
    repeated = {"pt": "repetiu", "ar": "كرر|كررت", "ja": "繰り返した", "ko": "반복했다",
                "en": "repeated", "it": "ripeté|ripetè", "es": "repitió",
                "fr": "répéta", "de": "wiederholte"}
    edits = {}
    for i in range(1, len(target)):
        pair = leading_pair(target[i-1], tgt)
        if not pair or not target[i-1].lstrip().startswith(pair[0]):
            continue
        opening, close = pair
        before, after = target[i-1].rstrip(), target[i].lstrip()
        if not (before.count(opening) == before.count(close) == 1
                and before.endswith(close) and after.startswith(close)):
            continue
        tag = after[1:].lstrip()
        if not re.match(r"(?:(?:" + SUBJECT[tgt] + r")\s+)?(?:" + REPORTING_VERB[tgt]
                        + "|" + repeated[tgt] + r")\b", tag, re.I):
            continue
        if source[i].lstrip().startswith(tuple(c for _, c in QUOTES[src])):
            edits[i-1] = remove_outer_close(target[i-1], close)
        elif source[i].lstrip().startswith(("—", "–")):
            edits[i] = tag
    return edits


def scope_edits(request, edition, src, tgt, next_source=""):
    result = {}
    for i, (p, q) in enumerate(zip(request.paragraphs, edition.paragraphs, strict=True)):
        following = request.paragraphs[i+1:i+2]
        continuation = following[0].sentences[0].source if following and following[0].sentences else next_source
        source = [s.source for s in p.sentences]
        target = [s.target for s in q.sentences]
        previous = " ".join(s.source for s in request.paragraphs[i-1].sentences) if i else ""
        edits = explicit_scope_patch(source, target, src, tgt, continuation, previous)
        merged = [edits.get(j, text) for j, text in enumerate(target)]
        edits.update(doubled_attribution_close(source, merged, src, tgt))
        if edits:
            result[p.par_id] = edits
    return result


def corroborated_close(source, target, index, src, tgt, continuation=""):
    """Remove one reported extra closer when every sentence then has matching outer depth."""
    if index + 1 >= len(source):
        return None
    for left in QUOTES[src]:
        for right in QUOTES[tgt]:
            revised = remove_outer_close(target[index], right[1])
            if revised is None or left[1] in source[index]:
                continue
            # Inner dialogue and apostrophes at this boundary need separate attribution.
            if any(mark in source[index] for pair in inner_pairs(src, left) for mark in pair
                   if mark != "’") or source[index].rstrip(TERMINAL).endswith("’"):
                continue
            trial = list(target)
            trial[index] = revised
            expected = depths(source, *left)
            if expected[index] != 1 or expected[index+1] < 0 or min(expected) < 0:
                continue
            if expected != depths(trial, *right):
                continue
            # A later explicit close or a continued quotation at the next paragraph/page.
            ends_later = any(left[1] in line for line in source[index+1:])
            if ends_later or continuation.lstrip().startswith(left[0]):
                return revised
    return None
