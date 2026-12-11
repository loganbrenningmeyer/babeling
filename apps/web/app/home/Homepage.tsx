import { Suspense } from "react";

import type { Book } from "../(protected)/browse/Catalog";
import readingGrid from "../components/ReadingGrid.module.css";
import { getApiBaseUrl } from "@/lib/server-api";
import { HomeIntro } from "./HomeIntro";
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
  return <div className={styles.page}>
    <div className={`${styles.hero} ${readingGrid.pageGutter}`}>
      <div className={`${styles.layout} ${readingGrid.pageContent}`}>
        <HomeIntro signedIn={signedIn} />
        <StudyPreview excerpt={homeExcerpt} opening={openingPassage} />
      </div>
    </div>
    <Suspense fallback={null}><HomepageShelf signedIn={signedIn} /></Suspense>
  </div>;
}
