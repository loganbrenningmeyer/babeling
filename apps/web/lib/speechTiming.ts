import type { Cluster } from "./textClusters";

export type WordTiming = { word: string; start: number; end: number };
export type SpeechCue = { start: number; end: number; first: number; last: number };

function spokenLetters(text: string) {
  return text.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu, "");
}

// Align inside the selected passage, in reading order. One displayed cluster may
// contain several timed pieces (a clitic), or one timed word may span clusters.
export type SpeechToken = Pick<Cluster, "text" | "start" | "end">;

export function mapSpeechCues(clusters: SpeechToken[], timings: WordTiming[]): SpeechCue[] {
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
