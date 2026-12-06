import { eld } from "eld/extrasmall";

function reliableLanguage(words: string[]) {
  const result = eld.detect(words.join(" "));
  return result.isReliable() ? result.language : undefined;
}

self.onmessage = ({ data }: MessageEvent<{ id: number; sample: string }>) => {
  const words = data.sample.trim().split(/\s+/u);
  let language: string | undefined;
  if (words.length >= 10) {
    const middle = Math.floor(words.length / 2);
    const first = reliableLanguage(words.slice(0, middle));
    if (first && first === reliableLanguage(words.slice(middle))) language = first;
  }
  self.postMessage({ id: data.id, language });
};
