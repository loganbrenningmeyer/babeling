import Image from "next/image";
import { Suspense } from "react";

import type { Book } from "../(protected)/browse/Catalog";
import readingGrid from "../components/ReadingGrid.module.css";
import { getApiBaseUrl } from "@/lib/server-api";
import { ReadingActions } from "./ReadingActions";
import { homeExcerpt, openingPassage } from "./excerpt";
import { CatalogShelf, type ShelfBook } from "./CatalogShelf";
import { StudyPreview } from "./StudyPreview";
import styles from "./Home.module.css";

async function loadShelf(): Promise<ShelfBook[]> {
  const base = getApiBaseUrl();
  if ("error" in base) return [];

  try {
    const response = await fetch(`${base.API_BASE_URL}/catalog`, {
      next: { revalidate: 300 },
      signal: AbortSignal.timeout(2500),
    });
    if (!response.ok) return [];
    const catalog: Pick<Book, "id" | "cover" | "editions" | "original">[] = await response.json();
    return catalog.flatMap(({ id, cover, editions, original }) => {
      const title = (editions[original] ?? editions.en ?? Object.values(editions)[0])?.title;
      return cover && title ? [{ id, title, cover }] : [];
    });
  } catch {
    return [];
  }
}

async function HomepageShelf({ signedIn }: { signedIn: boolean }) {
  const books = await loadShelf();
  return books.length > 0 ? <CatalogShelf books={books} signedIn={signedIn} /> : null;
}

export function Homepage({ signedIn }: { signedIn: boolean }) {
  return <div className={styles.page} lang="en">
    <div className={`${styles.hero} ${readingGrid.pageGutter}`}>
      <div className={`${styles.layout} ${readingGrid.pageContent}`}>
        <header className={styles.opener}>
          <h1 className="type-display">Bilingual reading<br /><em>made simple.</em></h1>
          <p className="type-ui-lead">Reading in another language, with training wheels.</p>
          <figure>
            <Image src="/home/tower-of-babel.png" alt="Ink illustration of the Tower of Babel."
              width={960} height={688} sizes="(max-width: 767px) 115vw, (max-width: 900px) 160px, 440px" priority />
          </figure>
          <ReadingActions signedIn={signedIn} />
        </header>
        <StudyPreview excerpt={homeExcerpt} opening={openingPassage} />
      </div>
    </div>
    <Suspense fallback={null}><HomepageShelf signedIn={signedIn} /></Suspense>
  </div>;
}
