import { useEffect, useState } from "react";
import styles from "@/components/ScopeControl/ScopeControl.module.css";

const voices: Record<string, Record<string, string>> = {
  en: { "enGBf1-m1": "UK · Female", "enGBm4-m1": "UK · Male", "enUSf-v4": "US · Female", "enUSm-v6": "US · Male" },
  es: { "esESf21-v1": "Spain · Female", "esESm12-v1": "Spain · Male", "esMXf-v2": "Mexico · Female", "esMXm-v1": "Mexico · Male" },
  fr: { "frFRf-v4": "France · Female", "frFRm-v4": "France · Male" },
  de: { "deDEf-v6": "Germany · Female", "deDEm-v1": "Germany · Male" },
  it: { "itITf-v5": "Italy · Female", "itITm-v1": "Italy · Male" },
};

const key = (lang: string) => "babeling.previewVoice." + lang;

export function usePreviewVoice(enabled: boolean, stop: () => void) {
  const [saved, setSaved] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!enabled || window.location.origin !== "https://local.babeling.app") return;
    const choices: Record<string, string> = {};
    for (const lang of Object.keys(voices)) {
      let id = "";
      try { id = localStorage.getItem(key(lang)) ?? ""; } catch { /* Session only. */ }
      choices[lang] = Object.hasOwn(voices[lang], id) ? id : "";
    }
    setSaved(choices);
  }, [enabled]);

  function choose(lang: string, id: string) {
    stop();
    setSaved(previous => ({ ...previous, [lang]: id }));
    try { localStorage.setItem(key(lang), id); } catch { /* Session only. */ }
  }

  function settings(lang: string, label: string) {
    if (!enabled || saved[lang] === undefined) return null;
    return (
      <fieldset className={styles.choices}>
        <legend className="font-mono"><span className={styles.headingTint}>Voice · {label}</span></legend>
        <select aria-label={`Voice · ${label}`} className="w-full cursor-pointer bg-popover p-2 text-sm text-popover-foreground"
          value={saved[lang]} onChange={event => choose(lang, event.target.value)}>
          <option value="">Automatic</option>
          {Object.entries(voices[lang]).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </fieldset>
    );
  }
  return { saved, settings };
}
