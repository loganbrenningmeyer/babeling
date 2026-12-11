import { useState } from "react";
import { ChevronDown } from "lucide-react";
import styles from "./ChapterOpener.module.css";

export function ChapterOpener({ page }: { page: number }) {
  const [open, setOpen] = useState(true);
  const rain = page === 1;
  return <header className={styles.opener} data-rain={rain} data-folded={!open}>
    <div className={styles.strip}>
      <span>Weather notes</span>
      <button type="button" aria-expanded={open} aria-controls="chapter-print" onClick={() => setOpen(!open)}>
        {open ? "Fold cover" : "Show cover"} <ChevronDown size={14} />
      </button>
    </div>
    <div className={styles.print} id="chapter-print" hidden={!open}>
      <div className={styles.title}>
        <span className={styles.kicker}>Section {rain ? "02" : "01"} / 02</span>
        <h2 lang="fr">{rain ? "La pluie" : "Le vent"}</h2>
        <p>{rain ? "The rain" : "The wind"}</p>
      </div>
      <div className={styles.woodcut} aria-hidden="true">
        <i className={styles.sun} /><i className={styles.line} /><i className={styles.line} /><i className={styles.line} />
      </div>
    </div>
  </header>;
}
