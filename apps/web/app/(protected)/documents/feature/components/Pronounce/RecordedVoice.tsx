import { useEffect, useState } from "react";
import { useMessages } from "@/app/hooks/useMessages";
import styles from "@/components/ScopeControl/ScopeControl.module.css";

type Voice = { region?: string; gender?: "female" | "male"; name?: string };

const VOICES: Record<string, Voice> = {
  "enGBf1-m1": { region: "GB", gender: "female" }, "enGBm4-m1": { region: "GB", gender: "male" },
  "enUSf-v4": { region: "US", gender: "female" }, "enUSm-v6": { region: "US", gender: "male" },
  "esESf21-v1": { region: "ES", gender: "female" }, "esESm12-v1": { region: "ES", gender: "male" },
  "esMXf-v2": { region: "MX", gender: "female" }, "esMXm-v1": { region: "MX", gender: "male" },
  "frFRf-v4": { region: "FR", gender: "female" }, "frFRm-v4": { region: "FR", gender: "male" },
  "deDEf-v6": { region: "DE", gender: "female" }, "deDEm-v1": { region: "DE", gender: "male" },
  "itITf-v5": { region: "IT", gender: "female" }, "itITm-v1": { region: "IT", gender: "male" },
  "ptBR-fA-b73a6f94": { region: "BR", gender: "female" }, "ptBR-mD-d2a7a4e4": { region: "BR", gender: "male" },
  "jaJP-fE-47e6b988": { region: "JP", gender: "female" }, "jaJP-mB-678cac52": { region: "JP", gender: "male" },
  "koKR-fB-05295e14": { region: "KR", gender: "female" }, "koKR-mA-1b63bc80": { region: "KR", gender: "male" },
  "arSilmaOmarV2": { name: "Omar" }, "arSilmaStudioV2": { name: "Studio" },
};

const key = (lang: string) => "babeling.voice." + lang;

function savedVoice(lang: string) {
  try { return localStorage.getItem(key(lang)) ?? ""; } catch { return ""; }
}

/** Voices recorded for this catalog book, and the reader's choice for each language. */
export function useRecordedVoice(book: string | undefined, enabled: boolean, stop: () => void) {
  const [loaded, setLoaded] = useState<{ book: string; voices: Record<string, string[]> }>();
  const [chosen, setChosen] = useState<Record<string, string>>({});
  const { voice: labels } = useMessages().reader.listen;

  useEffect(() => {
    if (!enabled || !book) return;
    const request = new AbortController();
    fetch("/api/catalog-audio/" + encodeURIComponent(book), { signal: request.signal })
      .then(res => res.ok ? res.json() : {})
      .then((voices: Record<string, string[]>) => setLoaded({ book, voices }))
      .catch(() => { /* Live speech still works. */ });
    return () => request.abort();
  }, [book, enabled]);

  const voices = enabled && loaded && loaded.book === book ? loaded.voices : {};

  /** Undefined when the book has no recordings in this language. Empty means the default voice. */
  function choice(lang: string) {
    const listed = voices[lang];
    if (!listed?.length) return undefined;
    const id = chosen[lang] ?? savedVoice(lang);
    return listed.includes(id) ? id : "";
  }

  function choose(lang: string, id: string) {
    stop();
    setChosen(previous => ({ ...previous, [lang]: id }));
    try { localStorage.setItem(key(lang), id); } catch { /* Session only. */ }
  }

  function settings(lang: string, label: string) {
    const value = choice(lang);
    if (value === undefined || voices[lang].length < 2) return null;
    const regions = new Intl.DisplayNames([document.documentElement.lang || "en"], { type: "region" });
    const name = (id: string) => {
      const voice = VOICES[id];
      if (!voice) return id;
      return voice.name ?? [voice.region && regions.of(voice.region), voice.gender && labels[voice.gender]].filter(Boolean).join(" · ");
    };
    const heading = `${labels.heading} · ${label}`;
    return (
      <fieldset className={styles.choices}>
        <legend className="font-mono"><span className={styles.headingTint}>{heading}</span></legend>
        <select aria-label={heading} className="w-full cursor-pointer bg-popover p-2 text-sm text-popover-foreground"
          value={value || voices[lang][0]} onChange={event => choose(lang, event.target.value)}>
          {voices[lang].map(id => <option key={id} value={id}>{name(id)}</option>)}
        </select>
      </fieldset>
    );
  }

  return { choice, settings };
}
