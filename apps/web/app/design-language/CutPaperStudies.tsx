"use client";

import { useState } from "react";
import { CutPaperPosters } from "./CutPaperPosters";
import { BrokenSeamStudy } from "./BrokenSeamStudy";
import { PaperShapeStudies } from "./PaperShapeStudies";
import styles from "./CutPaperStudies.module.css";

export function CutPaperStudies() {
  const [showPaper, setShowPaper] = useState(true);
  return <section id="cut-paper" aria-labelledby="cut-paper-title" className="border-b border-border py-8">
    <div className="flex flex-wrap items-baseline justify-between gap-3">
      <h2 id="cut-paper-title" className="text-2xl font-semibold tracking-tight">Cut paper behind type</h2>
      <label className="flex cursor-pointer items-center gap-2 text-sm">
        <input type="checkbox" checked={showPaper} onChange={event => setShowPaper(event.target.checked)} className="accent-index-blue" />
        Show shapes
      </label>
    </div>
    <div className={styles.gallery} data-shapes={showPaper}>
      <figure>
        <div className={styles.hero}>
          <div className={styles.label}>Library</div>
          <div className={styles.heroTitle}>The reading<br /><span className={styles.block}>room.</span></div>
        </div>
        <figcaption><strong>Hero · cut block</strong> A blunt piece of blue paper holds the last word. Its angled ends interrupt the silhouette while the letters stay level.</figcaption>
      </figure>
      <figure>
        <div className={styles.chapter}>
          <div className={styles.label}>Chapter 02</div>
          <div className={styles.chapterTitle} lang="fr">Le <span className={styles.sliver}>vent</span></div>
          <p lang="fr">Le vent traverse la place avant la pluie.</p>
        </div>
        <figcaption><strong>Chapter · ochre sliver</strong> An uneven strip runs behind the foot of one word. The passage below keeps its plain paper background.</figcaption>
      </figure>
      <figure>
        <div className={styles.index}>
          <div className={styles.label}>Contents</div>
          <div className={styles.indexTitle}><span className={styles.disc}>03</span><span>High water</span></div>
        </div>
        <figcaption><strong>Index · clipped disc</strong> A single vermilion scrap picks out the chapter number. The chapter name stays in ordinary ink.</figcaption>
      </figure>
    </div>
    <h3 className="mt-8 text-lg font-semibold">Full-title compositions</h3>
    <CutPaperPosters showPaper={showPaper} />
    <BrokenSeamStudy showPaper={showPaper} />
    <PaperShapeStudies showPaper={showPaper} />
  </section>;
}
