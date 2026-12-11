import type { Metadata } from "next";
import Link from "next/link";
import Edition from "./Edition";
import LibraryIndex from "./LibraryIndex";
import PrintRoom from "./PrintRoom";
import Bookshop from "./Bookshop";
import styles from "./Study.module.css";

export const metadata: Metadata = { title: "Catalog study · Babeling" };

const directions = [
  { key: "bookshop", label: "Bookshelves", component: Bookshop },
  { key: "edition", label: "Editorial edition", component: Edition },
  { key: "print", label: "Print room", component: PrintRoom },
  { key: "index", label: "Library index", component: LibraryIndex },
];

export default async function CatalogStudy({ searchParams }: { searchParams: Promise<{ view?: string }> }) {
  const { view } = await searchParams;
  const current = directions.find(({ key }) => key === view) ?? directions[0];
  const Selected = current.component;
  return <>
    <nav aria-label="Catalog study variants" className={styles.switcher}>
      <span>Design study</span>
      {directions.map(({ key, label }) => <Link href={`/catalog-study?view=${key}`} key={key} aria-current={key === current.key ? "page" : undefined}>{label}</Link>)}
    </nav>
    <Selected />
  </>;
}
