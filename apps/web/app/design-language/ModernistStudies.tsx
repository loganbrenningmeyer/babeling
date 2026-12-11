"use client";

import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import styles from "./ModernistStudies.module.css";

const chapters = ["The departure", "At the crossing", "The return"];
const spreads = ["Facing", "Stacked"] as const;

export function ModernistStudies() {
  const [chapter, setChapter] = useState(1);
  const [spread, setSpread] = useState<typeof spreads[number]>("Facing");
  const [cover, setCover] = useState(0);

  return <section id="modernist-studies" aria-labelledby="studies-heading" className="border-b border-border py-8">
    <h2 id="studies-heading" className="text-2xl font-semibold tracking-tight">Modernist design studies</h2>
    <p className="mt-2 max-w-[74ch] text-sm leading-relaxed text-muted-foreground">
      Three playground variants for the contents, reader settings, and library. Each explores a different use of scale, geometry, or silhouette.
    </p>
    <dl className={styles.guidelines}>
      <div><dt>Composition</dt><dd>Choose a shared left edge, then give one element most of the visual weight. Leave open space beside it. Use fine rules to connect related information.</dd></div>
      <div><dt>Type</dt><dd>Keep Helvetica Neue for titles and controls, IBM Plex Mono for labels, and Paperback serif for passages. A large chapter number beside a small label creates hierarchy with the existing fonts.</dd></div>
      <div><dt>Color</dt><dd>The existing palette works. Begin with paper and ink, use index blue for the active control, and keep amber for selected words. A cover can borrow the same blue as a solid field.</dd></div>
    </dl>

    <div className={styles.studies}>
      <figure>
        <div className={styles.plate} data-page-style="paper">
          <div className={styles.micro}>Contents</div>
          <div className={styles.number} aria-hidden="true">{String(chapter + 1).padStart(2, "0")}</div>
          <div role="group" aria-label="Sample chapters" className={styles.chapterList}>
            {chapters.map((title, i) => <button key={title} aria-pressed={i === chapter} onClick={() => setChapter(i)}>
              <span className={styles.micro}>{String(i + 1).padStart(2, "0")}</span>{title}
            </button>)}
          </div>
        </div>
        <figcaption><h3>Swiss modernism · Contents</h3><p>The chapter number and the index share a left edge. The jump in scale makes the current chapter visible at a glance. Select a row to move the emphasis.</p></figcaption>
      </figure>

      <figure>
        <div className={styles.plate} data-page-style="paper">
          <div className={styles.micro}>Reading layout</div>
          <div role="group" aria-label="Sample reading layout" className={styles.layoutControls}>
            {spreads.map(value => <button key={value} aria-pressed={spread === value} onClick={() => setSpread(value)}>
              <span className={styles.layoutGlyph} data-stacked={value === "Stacked"} aria-hidden="true"><i /><i /></span>
              {value}
            </button>)}
          </div>
          <div className={styles.excerpt} data-stacked={spread === "Stacked"}>
            <div><span className={styles.micro}>FR</span><p lang="fr">Le vent se lève.</p></div>
            <div><span className={styles.micro}>EN</span><p>The wind rises.</p></div>
          </div>
        </div>
        <figcaption><h3>Bauhaus geometry · Layout selector</h3><p>Two rectangles diagram the two passages. Their arrangement previews each choice before you select it. A blue underline holds the active state as the text reflows.</p></figcaption>
      </figure>

      <figure>
        <div className={styles.coverPlate} data-page-style="paper">
          <div className={styles.cover} data-night={cover === 1}>
            <div className={styles.micro}>Bilingual collection</div>
            <div className={styles.art} aria-hidden="true"><i /><b /></div>
            <div className={styles.coverTitle}>{cover === 0 ? "Migration" : "Nightfall"}</div>
          </div>
          <div className={styles.pager}>
            <button onClick={() => setCover(0)} disabled={cover === 0} aria-label="Previous collection cover"><ChevronLeft size={16} /></button>
            <span className={styles.micro} aria-live="polite">{cover + 1} / 2</span>
            <button onClick={() => setCover(1)} disabled={cover === 1} aria-label="Next collection cover"><ChevronRight size={16} /></button>
          </div>
        </div>
        <figcaption><h3>Mid-century graphics · Collection cover</h3><p>A bird in flight and a moon above a roof give each book a distinct silhouette. The flat colors, angular cuts, and fixed title position keep the pair recognizable at thumbnail size.</p></figcaption>
      </figure>
    </div>
  </section>;
}
