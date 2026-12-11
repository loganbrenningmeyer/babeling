import { palette } from "@/lib/palette";

import styles from "./CutPaperStudies.module.css";

export function CutPaperPosters({ showPaper }: { showPaper: boolean }) {
  return <div id="interlocking-paper" className={`${styles.gallery} ${styles.posters}`} data-shapes={showPaper}>
    <figure>
      <div className={styles.poster}>
        <svg viewBox="0 0 300 340" aria-hidden="true" preserveAspectRatio="none">
          <path fill={palette.ochre} d="M13 28 222 8 235 83 46 101Z"/>
          <path fill={palette.vermilion} d="m30 229 258-22-9 109-253 12 7-49-19-12Z"/>
          <path fill={palette.printBlue} d="m9 78 273-25 13 86-14 45 10 64-267 32-9-77 9-30Z"/>
        </svg>
        <div className={styles.stackedTitle}>Parallel<br/>lines</div>
      </div>
      <figcaption><strong>Collection hero · layered sheets</strong> One blue sheet carries the entire title. Ochre and vermilion show at opposite ends, so the composition reads as three overlapping pieces.</figcaption>
    </figure>
    <figure>
      <div className={`${styles.poster} ${styles.mosaic}`}>
        <svg viewBox="0 0 300 340" aria-hidden="true" preserveAspectRatio="none">
          <defs>
            <pattern id="paper-contours" width="360" height="390" patternUnits="userSpaceOnUse">
              <rect width="360" height="390" fill={palette.vermilion}/>
              {Array.from({ length: 23 }, (_, n) => <ellipse key={n} cx="240" cy="275" rx={20+n*13} ry={36+n*16} fill="none" stroke={palette.paper} strokeOpacity=".42" strokeWidth="1.2"/>)}
            </pattern>
          </defs>
          <path fill="url(#paper-contours)" d="M7 13 87 8 88 63 8 69Z M93 8 230 6 228 74 170 72 172 56 93 62Z M236 6 294 9 292 178 237 173Z M9 177 61 177 65 326 7 332Z M70 269 178 265 181 330 71 326Z M185 266 293 256 295 329 188 331Z"/>
          <path fill={palette.ochre} d="M7 75 164 62 164 78 229 80 231 172 7 171Z M67 179 292 184 292 250 70 263Z"/>
          <path fill={palette.ink} d="m15 45 55-21-13 16-16 1-20 13Z"/>
        </svg>
        <div lang="fr" className={styles.mosaicTitle}><span>Entre</span> <span>lignes</span></div>
      </div>
      <figcaption><strong>Book cover · interlocking tiles</strong> Each line of type occupies a separate ochre tile. Narrow paper seams turn around the words, and contour lines continue across the red fragments.</figcaption>
    </figure>
    <figure>
      <div className={`${styles.poster} ${styles.ticket}`}>
        <svg viewBox="0 0 300 340" aria-hidden="true" preserveAspectRatio="none">
          <path fill={palette.printBlue} d="M10 23 293 8 291 107 255 113 254 129 12 142Z"/>
          <circle cx="231" cy="60" r="30" fill={palette.ochre}/>
          <path fill={palette.ink} d="M8 150 260 135 261 119 291 115 294 270 212 274 210 301 9 311Z"/>
          <path fill={palette.vermilion} d="m218 280 76-5-3 42-283 15 1-14 208-10Z"/>
          <path fill={palette.paper} d="m15 100 132-22-1 4-130 25Z m0 13 164-25-2 5-163 26Z"/>
        </svg>
        <div className={styles.ticketTitle}>Night<br/><i>train</i></div>
      </div>
      <figcaption><strong>Chapter opener · notched panels</strong> The ink title panel slots into a blue night sky. The moon and two fine rails suggest the chapter’s subject before the passage begins.</figcaption>
    </figure>
  </div>;
}
