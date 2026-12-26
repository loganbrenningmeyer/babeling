import type { Cluster } from "./textClusters";

export type WordTiming = { word: string; start: number; end: number; tokens?: [number, number] };
export type SpeechCue = { start: number; end: number; first: number; last: number };

function spokenLetters(text: string) {
  return text.normalize("NFKC").toLowerCase()
    // Audio marks can omit Arabic vowels, elongation or use Western digits.
    // Fold only the matching string, preserving reader text and token IDs.
    .replace(/[\u0640\u064B-\u065F\u0670]/gu, "")
    .replace(/[٠-٩۰-۹]/gu, digit => String(digit.charCodeAt(0) & 15))
    .replace(/[^\p{L}\p{M}\p{N}]/gu, "");
}

// Align inside the selected passage, in reading order. One displayed cluster may
// contain several timed pieces (a clitic), or one timed word may span clusters.
export type SpeechToken = Pick<Cluster, "text" | "start" | "end">;

export function mapSpeechCues(clusters: SpeechToken[], timings: WordTiming[]): SpeechCue[] {
  // Private catalog cues carry half-open token spans relative to this selection.
  if (clusters.length && timings[0]?.tokens) {
    const base = clusters[0].start;
    return timings.flatMap(({ tokens, start, end }) => {
      if (!tokens) return [];
      const covered = clusters.filter(c => c.end >= base + tokens[0] && c.start < base + tokens[1]);
      return covered.length ? [{ start, end, first: covered[0].start, last: covered[covered.length - 1].start }] : [];
    });
  }
  let letters = "";
  const owners: number[] = [];
  for (const cluster of clusters) {
    const part = spokenLetters(cluster.text);
    letters += part;
    for (let i = 0; i < part.length; i++) owners.push(cluster.start);
  }

  const cues: SpeechCue[] = [];
  let cursor = 0;
  for (const { word, start, end } of timings) {
    const part = spokenLetters(word);
    if (!part || !Number.isFinite(start) || !Number.isFinite(end)) continue;
    let at = letters.indexOf(part, cursor);
    // If the provider skipped or normalized text, resume at a word boundary.
    while (at > cursor && owners[at - 1] === owners[at]) {
      at = letters.indexOf(part, at + 1);
    }
    if (at < 0) continue;
    cursor = at + part.length;
    if (end > start) cues.push({ start, end, first: owners[at], last: owners[cursor - 1] });
  }
  return cues;
}
