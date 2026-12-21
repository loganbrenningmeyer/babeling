import { ARABIC_BETA, JAPANESE_BETA, KOREAN_BETA, type TextLang } from "@/types/langs";
import { enabledLanguages } from "@/types/languageOrder";

const detectedLanguages = enabledLanguages("eld");
type Language = TextLang;
export type LanguageSuggestion = Promise<Language | undefined>;

let worker: Worker | undefined;
let nextId = 0;
const pending = new Map<number, (language?: Language) => void>();

function getWorker() {
  if (worker) return worker;
  const instance = new Worker(new URL("./importLanguage.worker.ts", import.meta.url), { type: "module", name: "import-language" });
  instance.onmessage = ({ data }: MessageEvent<{ id: number; language?: string }>) => {
    pending.get(data.id)?.(detectedLanguages.find(code => code === data.language));
    pending.delete(data.id);
  };
  instance.onerror = event => {
    event.preventDefault();
    instance.terminate();
    worker = undefined;
    for (const resolve of pending.values()) resolve();
    pending.clear();
  };
  worker = instance;
  return instance;
}

export function preloadImportLanguage() {
  const start = () => {
    try { getWorker(); } catch { /* Manual language selection remains available. */ }
  };
  if (typeof window.requestIdleCallback === "function") {
    const id = window.requestIdleCallback(start, { timeout: 2000 });
    return () => window.cancelIdleCallback(id);
  }
  const id = window.setTimeout(start, 0);
  return () => window.clearTimeout(id);
}

async function readSample(input: File | string) {
  const size = typeof input === "string" ? input.length : input.size;
  const slice = (start: number, end: number) => typeof input === "string"
    ? input.slice(start, end) : input.slice(start, end).text();
  if (size <= 16_384) return slice(0, size);

  // Sample the body of long documents, away from titles and publisher boilerplate.
  const parts = await Promise.all([0.25, 0.75].map(ratio => {
    const middle = Math.floor(size * ratio);
    return slice(middle - 4096, middle + 4096);
  }));
  return parts.map(part => part.replace(/^\S*|\S*$/gu, "")).join(" ");
}

export async function detectImportLanguage(input: File | string): LanguageSuggestion {
  try {
    const sample = await readSample(input);
    if ((JAPANESE_BETA || KOREAN_BETA || ARABIC_BETA) && (typeof input === "string" || input.name.toLowerCase().endsWith(".txt"))) {
      const letters = sample.match(/\p{L}/gu) ?? [];
      if (JAPANESE_BETA && /[ぁ-ゖァ-ヺｦ-ﾝ]/u.test(sample)
        && letters.filter(c => /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}ー]/u.test(c)).length > letters.length / 2) return "ja";
      if (KOREAN_BETA && letters.length >= 2 && letters.filter(c => /\p{Script=Hangul}/u.test(c)).length > letters.length / 2) return "ko";
      if (ARABIC_BETA && letters.length >= 3 && letters.filter(c => /\p{Script=Arabic}/u.test(c)).length > letters.length / 2) return "ar";
    }
    const instance = getWorker();
    const id = nextId++;
    return await new Promise<Language | undefined>(resolve => {
      instance.postMessage({ id, sample });
      const timer = setTimeout(() => { pending.delete(id); resolve(undefined); }, 8000);
      pending.set(id, language => { clearTimeout(timer); resolve(language); });
    });
  } catch {
    return undefined;
  }
}
