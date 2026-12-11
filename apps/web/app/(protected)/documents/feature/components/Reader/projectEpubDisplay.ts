import type { EpubDisplay, EpubRun } from "../../types/document";
import type { AlignmentPayload } from "../../types/pageTranslation";
import type { TranslateSentence } from "../../types/translate";

const compact = (text: string) => text.replace(/\s/gu, "");
const lexical = (text: string) => /[\p{L}\p{N}]/u.test(text);
type Mark = "italic" | "bold";

// Index publisher hints by character offset. The same offsets work with saved
// tokens and with the sentence strings available before word alignment loads.
function sourceLayout(runs: EpubRun[], pieces: string[]) {
  const starts = new Map<number, EpubRun>();
  const spans: Record<Mark, { start: number; end: number }[]> = { italic: [], bold: [] };
  let content = "";
  for (const run of runs) {
    const start = content.length;
    content += compact(run.text);
    if (content.length === start) continue;
    if (!start || run.breaks) starts.set(start, run);
    for (const mark of ["italic", "bold"] as const) {
      if (!run[mark]) continue;
      const previous = spans[mark].at(-1);
      if (previous?.end === start) previous.end = content.length;
      else spans[mark].push({ start, end: content.length });
    }
  }
  const strings = pieces.map(compact);
  if (!content || strings.join("") !== content) return;
  let offset = 0;
  const piecesAt = strings.map(text => {
    const start = offset;
    offset += text.length;
    return { start, end: offset, line: starts.get(start) };
  });
  return { piecesAt, spans, length: content.length };
}

function copyLine(target: EpubRun, source: EpubRun) {
  if (source.breaks) target.breaks = source.breaks;
  if (source.indent) target.indent = source.indent;
  if (source.lineIndent) target.lineIndent = source.lineIndent;
}

function hasHint(run: EpubRun) {
  return run.color || run.breaks || run.indent || run.lineIndent || run.bold || run.italic;
}

export function projectSentenceDisplay(runs: EpubRun[], sentences: TranslateSentence[]): EpubDisplay | undefined {
  const layout = sourceLayout(runs, sentences.map(s => s.source));
  if (!layout || sentences.some(s => !s.target.trim())) return;
  const projected = layout.piecesAt.map(({ start, end, line }, i) => {
    const run: EpubRun = { text: sentences[i].target.trim() };
    if (line) copyLine(run, line);
    for (const mark of ["italic", "bold"] as const) {
      if (layout.spans[mark].some(span => span.start <= start && end <= span.end)) run[mark] = true;
    }
    return run;
  });
  if (projected.some(hasHint)) return { runs: projected };
}

function translatedCut(data: AlignmentPayload, cut: number, targetFirst: number, targetLast: number) {
  const { src, tgt, align } = data;
  const sid = src.sentIds[cut];
  const source = src.sentToWordIds[sid];
  const target = tgt.sentToWordIds[sid];
  if (!source?.length || !target?.length || target[0] < targetFirst || target[target.length - 1] > targetLast) return;
  if (cut === source[0]) return target[0];

  let left = -1, right = Infinity;
  let nearLeft = false, nearRight = false;
  const edges: { source: number; target: number }[] = [];
  for (const i of source) {
    for (const j of align.srcToTgt[i] ?? []) {
      if (tgt.sentIds[j] !== sid) continue;
      edges.push({ source: i, target: j });
      if (!lexical(src.words[i]) || !lexical(tgt.words[j])) continue;
      if (i < cut) {
        left = Math.max(left, j);
        if (cut - i <= 5) nearLeft = true;
      } else {
        right = Math.min(right, j);
        if (i - cut < 5) nearRight = true;
      }
    }
  }
  if (!nearLeft || !nearRight || left >= right) return;
  // Lexical links set the allowed interval. Punctuation links can distinguish
  // word starts inside it without overriding a crossing between linked words.
  const candidates = target.filter(j => left < j && j <= right && tgt.spaces[j - 1] && lexical(tgt.words[j]));
  if (candidates.length <= 1) return candidates[0];
  let best: number[] = [];
  let minCrossings = Infinity;
  for (const j of candidates) {
    const crossings = edges.reduce((count, edge) =>
      count + Number((edge.source < cut) !== (edge.target < j)), 0);
    if (crossings < minCrossings) {
      minCrossings = crossings;
      best = [j];
    } else if (crossings === minCrossings) best.push(j);
  }
  if (best.length === 1) return best[0];
  const punctuation = src.words[cut - 1].match(/[,;:.!?]$/u)?.[0];
  if (punctuation) {
    const matched = best.filter(j => tgt.words[j - 1].endsWith(punctuation));
    if (matched.length === 1) return matched[0];
  }
}

function pdfBoldRange(data: AlignmentPayload, members: Set<number>, targets: Set<number>,
  first: number, last: number, heading: boolean): [number, number] | undefined {
  const { tgt, align } = data;
  const bands: { start: number; end: number; evidence: Set<number> }[] = [];
  const linksAt = (j: number) => (align.tgtToSrc[j] ?? []);
  for (const j of [...targets].sort((a, b) => a - b)) {
    if (j < first || j > last) continue;
    const links = linksAt(j);
    const previous = bands.at(-1);
    const outside = links.length && links.every(i => !members.has(i));
    if (outside) continue;
    // An unrelated repeated word can have a link to the bold source phrase.
    // Keep it in a separate band when aligned plain prose comes between them.
    let separated = !previous || tgt.sentIds[previous.end] !== tgt.sentIds[j];
    for (let k = previous ? previous.end + 1 : j; !separated && k < j; k++) {
      const between = linksAt(k);
      separated = lexical(tgt.words[k]) && between.length > 0 && between.every(i => !members.has(i));
    }
    const band = separated ? { start: j, end: j, evidence: new Set<number>() } : previous!;
    if (separated) bands.push(band);
    band.end = j;
    if (links.every(i => members.has(i))) links.forEach(i => band.evidence.add(i));
  }
  bands.sort((a, b) => b.evidence.size - a.evidence.size);
  const best = bands[0];
  if (!best?.evidence.size || best.evidence.size === bands[1]?.evidence.size) return;
  if (heading && best.start === first && best.evidence.size >= 3) {
    // A capitalized clause can mark the end of a run-in heading whose final
    // short tail has no links.
    let next = best.end + 1;
    while (next <= last && next <= best.end + 3 && tgt.sentIds[next] === tgt.sentIds[best.end] &&
      !linksAt(next).length && /^\p{Ll}/u.test(tgt.words[next])) next++;
    if (next > best.end + 1 && next <= last && /^\p{Lu}/u.test(tgt.words[next]) &&
      linksAt(next).some(i => !members.has(i))) return [best.start, next - 1];
  }
  return [best.start, best.end];
}

export function projectAlignedDisplay(runs: EpubRun[], data: AlignmentPayload,
  sourceIds: number[], targetIds: number[], pdfEmphasis = false): EpubDisplay | undefined {
  if (!sourceIds.length || !targetIds.length) return;
  const { src, tgt, align } = data;
  const first = targetIds[0], last = targetIds[targetIds.length - 1];
  if (last - first + 1 !== targetIds.length) return;
  const layout = sourceLayout(runs, sourceIds.map(i => src.words[i]));
  if (!layout) return;
  const projected: EpubRun[] = targetIds.map(j => ({ text: tgt.words[j] }));
  if (runs.some(run => run.color)) {
    const colors = new Map<number,string | undefined>();
    let run = 0, end = compact(runs[0].text).length;
    layout.piecesAt.forEach(({start}, i) => {
      while (start >= end && run + 1 < runs.length) end += compact(runs[++run].text).length;
      colors.set(sourceIds[i], runs[run].color);
    });
    targetIds.forEach((id,i) => {
      const links = align.tgtToSrc[id] ?? [];
      const color = colors.get(links[0]);
      if (color && links.every(j => colors.get(j) === color)) projected[i].color = color;
    });
  }
  const cuts = new Map<number, EpubRun | null>();
  layout.piecesAt.forEach(({ line }, index) => {
    if (!line) return;
    if (!index) return copyLine(projected[0], line);
    const cut = translatedCut(data, sourceIds[index], first, last);
    if (cut === undefined || cut <= first) return;
    // If two source breaks claim the same gap, neither has a unique position.
    cuts.set(cut, cuts.has(cut) ? null : line);
  });
  let previous = first;
  for (const [cut, line] of cuts) {
    if (line && cut > previous) copyLine(projected[cut - first], line);
    previous = Math.max(previous, cut);
  }

  for (const mark of ["italic", "bold"] as const) {
    for (const span of layout.spans[mark]) {
      if (!span.start && span.end === layout.length) {
        projected.forEach(run => { run[mark] = true; });
        continue;
      }
      const members = new Set<number>();
      const targets = new Set<number>();
      layout.piecesAt.forEach(({ start, end }, k) => {
        if (start < span.start || end > span.end) return;
        const i = sourceIds[k];
        members.add(i);
        if (lexical(src.words[i])) {
          for (const j of align.srcToTgt[i] ?? []) if (lexical(tgt.words[j])) targets.add(j);
        }
      });
      // A fully styled sentence has an exact translated span even without word links.
      for (const i of members) {
        const sid = src.sentIds[i];
        const sentence = src.sentToWordIds[sid];
        if (sentence?.[0] !== i || !sentence.every(k => members.has(k))) continue;
        const translated = tgt.sentToWordIds[sid];
        if (translated?.length && translated.every(j => j >= first && j <= last)) {
          for (const j of translated) projected[j - first][mark] = true;
        }
      }
      if (!targets.size) continue;
      if (pdfEmphasis && mark === "bold") {
        const range = pdfBoldRange(data, members, targets, first, last, span.start === 0);
        if (range) {
          for (let j = range[0]; j <= range[1]; j++) projected[j - first].bold = true;
          continue;
        }
      }
      const start = Math.min(...targets), end = Math.max(...targets);
      if (start < first || end > last) continue;
      let clear = true;
      for (let j = start; j <= end; j++) {
        if (!lexical(tgt.words[j])) continue;
        const links = align.tgtToSrc[j] ?? [];
        if (!targets.has(j) || !links.length || links.some(i => !members.has(i))) clear = false;
      }
      if (clear) for (let j = start; j <= end; j++) projected[j - first][mark] = true;
    }
  }
  if (projected.some(hasHint)) return { runs: projected };
}
