"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { List } from "lucide-react";
import { useMessages } from "@/app/hooks/useMessages";
import { TOCSheet } from "@/app/(protected)/documents/feature/components/Navigation/TOCSheet";
import styles from "./ContentsStudy.module.css";

const chapters = [
  ["First light", "Première lumière", "Les fenêtres de la gare sont encore sombres. Au loin, une ligne claire apparaît entre les toits.", "The station windows are still dark. In the distance, a line of light appears between the rooftops."],
  ["The wind over the square and the road beyond the station", "Le vent", "Le vent traverse la place avant la pluie. Les enfants regardent les nuages derrière la gare. Une femme ferme la porte sans un mot.", "The wind crosses the square before the rain. The children watch the clouds behind the station. A woman closes the door without a word."],
  ["Rain on stone", "La pluie sur la pierre", "La première goutte laisse un cercle sur la pierre. Puis toute la place se met à briller.", "The first drop leaves a circle on the stone. Then the whole square begins to shine."],
  ["High water", "Les hautes eaux", "Sous le pont, la rivière monte. Une branche tourne lentement avant de disparaître.", "Under the bridge, the river rises. A branch turns slowly before it disappears."],
  ["A clearing", "Une éclaircie", "Une trouée de ciel bleu s’ouvre au-dessus des maisons. Sur le quai, quelqu’un replie son parapluie.", "A patch of blue sky opens above the houses. On the platform, someone folds their umbrella."],
  ["After dusk", "Après le crépuscule", "La dernière lumière glisse sur les rails. Dans la cour, les feuilles ne bougent plus.", "The last light slips across the tracks. In the courtyard, the leaves are still."],
];
const sections = [
  { title: "Part One: The Gathering Storm", chapter: 0, depth: 0, parentSectionId: null, firstPageNumber: 3, lastPageNumber: 88 },
  { title: chapters[0][0], chapter: 0, depth: 1, parentSectionId: 1, firstPageNumber: 4, lastPageNumber: 25 },
  { title: chapters[1][0], chapter: 1, depth: 1, parentSectionId: 1, firstPageNumber: 26, lastPageNumber: 88 },
  { title: chapters[2][0], chapter: 2, depth: 2, parentSectionId: 3, firstPageNumber: 55, lastPageNumber: 88 },
  { title: "Part Two: After the Rain", chapter: 3, depth: 0, parentSectionId: null, firstPageNumber: 109, lastPageNumber: 109 },
  { title: chapters[3][0], chapter: 3, depth: 1, parentSectionId: 5, firstPageNumber: 110, lastPageNumber: 138 },
  { title: chapters[4][0], chapter: 4, depth: 1, parentSectionId: 5, firstPageNumber: 139, lastPageNumber: 167 },
  { title: chapters[5][0], chapter: 5, depth: 1, parentSectionId: 5, firstPageNumber: 168, lastPageNumber: 184 },
].map((section, orderIndex) => ({ ...section, id: orderIndex + 1, orderIndex }));

export function ContentsStudy() {
  const [open, setOpen] = useState(true);
  const [selectedSection, setSelectedSection] = useState(sections[1]);
  const trigger = useRef<HTMLButtonElement>(null);
  const m = useMessages();
  const [title, french, study, reference] = chapters[selectedSection.chapter];
  function close() {
    setOpen(false);
    requestAnimationFrame(() => trigger.current?.focus());
  }
  return <article className={styles.page}>
    <div className={styles.pageHead}><Link href="/reader-study">← Reader study</Link><h1>Contents sidebar</h1></div>
    <div className={styles.frame} data-open={open} data-page-style="paper"
      onKeyDown={event => { if (event.key === "Escape" && open) close(); }}>
      <div className={styles.rail} hidden={!open}>
        <TOCSheet open={open} onClose={close} sections={sections} documentTitle="Weather notes" coverImageSrc={null}
          msgs={m.reader} currentPageNumber={selectedSection.firstPageNumber} onSelectSection={section => {
            setSelectedSection(sections[section.orderIndex]);
            if (window.matchMedia("(max-width: 640px)").matches) close();
          }} />
      </div>
      <section className={styles.reading} aria-label="Reading preview">
        <div className={styles.toolbar}><button ref={trigger} aria-controls="reader-contents" aria-expanded={open}
          onClick={() => open ? close() : setOpen(true)} aria-label="Toggle contents"><List size={18} />Contents</button><i>Weather notes</i></div>
        <div className={styles.excerpt} aria-live="polite">
          <span className={styles.micro}>Chapter {String(selectedSection.chapter + 1).padStart(2, "0")}</span>
          <h2 lang="fr">{french}</h2><p className={styles.subtitle}>{title}</p>
          <div className={styles.columns}>
            <div><h3>Français</h3><p lang="fr">{study}</p></div>
            <div><h3>English</h3><p>{reference}</p></div>
          </div>
        </div>
        <footer className={styles.micro}>{selectedSection.firstPageNumber} / {sections[sections.length - 1].lastPageNumber}</footer>
      </section>
    </div>
  </article>;
}
