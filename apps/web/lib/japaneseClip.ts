// A published pane contains only approved clips for its selected narrator.
export type JapaneseClips = Record<number, {
  surface: string;
  reading: string;
  asset: string;
  url: string;
}>;

export function japaneseClip(clips: JapaneseClips | undefined, index: number | undefined, text: string) {
  if (index === undefined) return;
  const entry = clips?.[index];
  if (!entry || entry.surface !== text || !/^[a-f0-9]{64}$/.test(entry.asset)) return;
  if (entry.url !== `/pronunciation/ja/${entry.asset}.flac`) return;
  return entry.url;
}
