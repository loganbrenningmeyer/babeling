export type Cluster = {
  // Inclusive bounds in the caller's word list.
  start: number;
  end: number;
  text: string;
  beforeWord: string;
  wordText: string;
  afterWord: string;
  anchorLocalIndex: number;
  afterSpace: string;
};

export function splitWordPunctuation(text: string, adjacentText = "") {
  const word = /[\p{L}\p{N}](?:[\s\S]*[\p{L}\p{M}\p{N}])?/u.exec(text);
  const wordStart = word?.index ?? text.length;
  let wordEnd = wordStart + (word?.[0].length ?? 0);
  // An elision like l’ can be its own token next to the following word.
  if (word && /^['’]$/.test(text.slice(wordEnd)) && /^\p{L}/u.test(adjacentText)) {
    wordEnd += 1;
  }
  return {
    beforeWord: text.slice(0, wordStart),
    wordText: text.slice(wordStart, wordEnd),
    afterWord: text.slice(wordEnd),
  };
}

export function isHyphenSuffix(token: string | undefined) {
  return /^-[A-Za-zÀ-ÖØ-öø-ÿ]{1,6}$/.test(token ?? "");
}

/**************************
 * `buildClusters()`
 * -- Group punctuation / clitics with nearby words for rendering
 * -- Keep the original word indices for hover and saved highlights
 **************************/
export function buildClusters(words: string[], spaces: string[]): Cluster[] {
  const LEADING_PUNCT = new Set(['"', "'", "“", "‘", "(", "[", "{", "「", "『", "《", "〈", "【", "〔"]);
  const TRAILING_PUNCT = new Set([
    "،", "؛", "؟", "۔", "٪", ",", ".", ";", ":", "!", "?", "…", "...",
    '"', "'", "”", "’",
    ")", "]", "}", "%", "」", "』", "》", "〉", "】", "〕", "。", "！", "？", "，",
  ]);

  const isInlineNoNewlineSpace = (s: string) => s === "" || /^[^\S\n]+$/.test(s);

  const isApostropheClitic = (tok: string | undefined) => {
    if (!tok) return false;
    return /^[’'][A-Za-z]+$/.test(tok);
  };

  // German »Wort« and French « mot » use opposite guillemet directions.
  // Keep the outer space outside the inline block so justification can stretch it.
  const isLeading = (i: number) => {
    const token = words[i] ?? "";
    if (token === "»" || token === "›") {
      return !spaces[i] && /^[\p{L}\p{N}]/u.test(words[i + 1] ?? "");
    }
    if (token === "«" || token === "‹") {
      return i === 0 || !!spaces[i - 1] || (!spaces[i] && /^[\p{L}\p{N}]/u.test(words[i + 1] ?? ""));
    }
    return LEADING_PUNCT.has(token);
  };

  const isTrailing = (i: number) => {
    const token = words[i] ?? "";
    return TRAILING_PUNCT.has(token) || ("«»‹›".includes(token) && token.length === 1 && !isLeading(i));
  };

  const normalizeSpaceForPunct = (next: number, space: string) => {
    if (!isTrailing(next)) return space;

    if (isInlineNoNewlineSpace(space)) {
      // Keep inline punctuation attached across line wraps, including spaced French punctuation.
      return space.replace(/ /g, "\u00A0").replace(/\u202F/g, "\u00A0");
    }
    return space;
  };

  const clusters: Cluster[] = [];
  let i = 0;

  while (i < words.length) {
    const start = i;
    let end = i;
    let text = words[i] ?? "";

    if (
      isLeading(i) &&
      isInlineNoNewlineSpace(spaces[i] ?? "") &&
      words[i + 1] !== undefined
    ) {
      const nextToken = words[i + 1]!;
      text += (spaces[i] ?? "") + nextToken;
      end = i + 1;
    }

    while (isTrailing(end + 1) && isInlineNoNewlineSpace(spaces[end] ?? "")) {
      const nextToken = words[end + 1] ?? "";
      const space = spaces[end] ?? "";
      text += normalizeSpaceForPunct(end + 1, space) + nextToken;
      end += 1;
    }

    while (words[end + 1] === "." && isInlineNoNewlineSpace(spaces[end] ?? "")) {
      text += (spaces[end] ?? "") + ".";
      end += 1;
    }

    while (
      isHyphenSuffix(words[end + 1]) &&
      isInlineNoNewlineSpace(spaces[end] ?? "")
    ) {
      const nextTok = words[end + 1]!;
      text += (spaces[end] ?? "") + nextTok;
      end += 1;
    }

    if (isApostropheClitic(words[end + 1]) && isInlineNoNewlineSpace(spaces[end] ?? "")) {
      const nextToken = words[end + 1]!;
      const space = spaces[end] ?? "";
      text += normalizeSpaceForPunct(end + 1, space) + nextToken;
      end += 1;
    }

    if (
      (words[end + 1] === "'" || words[end + 1] === "’") &&
      isInlineNoNewlineSpace(spaces[end] ?? "") &&
      /^[A-Za-z]{1,3}$/.test(words[end + 2] ?? "") &&
      isInlineNoNewlineSpace(spaces[end + 1] ?? "")
    ) {
      const apost = words[end + 1]!;
      const suffix = words[end + 2]!;
      text += (spaces[end] ?? "") + apost;
      text += (spaces[end + 1] ?? "") + suffix;
      end += 2;
    }

    // Use the following word as the tap target when a cluster opens with punctuation.
    const anchorLocalIndex =
      isLeading(start) && end > start ? start + 1 : start;

    const nextTokenAfter = words[end + 1];
    const rawAfterSpace = spaces[end] ?? "";
    const afterSpace = normalizeSpaceForPunct(end + 1, rawAfterSpace);

    clusters.push({
      start,
      end,
      text,
      ...splitWordPunctuation(text, rawAfterSpace ? "" : nextTokenAfter),
      anchorLocalIndex,
      afterSpace,
    });
    i = end + 1;
  }

  return clusters;
}

