"use client";

import Image from "next/image";
import { ArrowUpRight, Search } from "lucide-react";
import { useId, useState } from "react";
import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { CatalogControls } from "./CatalogControls";
import { books, type Book } from "./catalog";
import styles from "./Edition.module.css";

const shelves = ["Short reads", "Spanish originals", "All books"] as const;
type Shelf = (typeof shelves)[number];

function searchKey(text: string) {
  return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase().trim();
}

function jacket(book: Book, sizes: string, priority = false) {
  return <Image src={book.cover} alt="" fill sizes={sizes} priority={priority} unoptimized className={styles.art} />;
}

function BookPreview({ book, featured = false }: { book: Book; featured?: boolean }) {
  return (
    <Dialog>
      <DialogTrigger asChild>
        {featured ? (
          <button className={styles.previewLink}>Read the opening <ArrowUpRight size={16} aria-hidden="true" /></button>
        ) : (
          <button className={styles.tile} aria-label={`Preview ${book.title} by ${book.author}`}>
            <span className={styles.jacket}>{jacket(book, "(max-width: 580px) 42vw, (max-width: 900px) 23vw, 210px")}</span>
            <span className={styles.tileTitle}>{book.title}</span>
            <span className={styles.tileAuthor}>{book.author}</span>
          </button>
        )}
      </DialogTrigger>
      <DialogContent className={styles.preview}>
        <div className={styles.previewTop}>
          <div className={styles.previewCover}>{jacket(book, "104px")}</div>
          <div>
            <p className={styles.smallLabel}>{book.genre}</p>
            <DialogTitle className={styles.previewTitle}>{book.title}</DialogTitle>
            <p className={styles.previewAuthor}>{book.author}</p>
          </div>
        </div>
        <DialogDescription className={styles.description}>{book.note}</DialogDescription>
        {book.id === "don-quijote" && (
          <section className={styles.excerpt} aria-label="Opening passage">
            <div>
              <h3>Spanish</h3>
              <p lang="es">En un lugar de la Mancha, de cuyo nombre no quiero acordarme, no ha mucho tiempo que vivía un hidalgo de los de lanza en astillero, adarga antigua, rocín flaco y galgo corredor.</p>
            </div>
            <div>
              <h3>English</h3>
              <p>In a village of La Mancha, whose name I have no wish to recall, there lived, not long ago, a gentleman of the sort who kept a lance on the rack, an old shield, a lean horse, and a swift greyhound.</p>
            </div>
          </section>
        )}
        <dl className={styles.previewMeta}>
          <div><dt>Reading language</dt><dd>Spanish</dd></div>
          <div><dt>Original language</dt><dd>{book.original}</dd></div>
        </dl>
      </DialogContent>
    </Dialog>
  );
}

export default function Edition() {
  const [shelf, setShelf] = useState<Shelf>("Short reads");
  const [query, setQuery] = useState("");
  const [genre, setGenre] = useState("");
  const listId = useId();
  const featured = books.find((book) => book.id === "don-quijote") ?? books[0];
  const search = searchKey(query);
  const filtered = books.filter((book) => {
    if (shelf === "Short reads") return book.short;
    if (shelf === "Spanish originals") return book.original === "Spanish";
    return (!genre || genre === book.genre) && searchKey(`${book.title} ${book.author}`).includes(search);
  });

  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <h1>Catalog</h1>
        <CatalogControls />
      </header>

      <article className={styles.feature} aria-labelledby="edition-feature-title">
        <div className={styles.featureText}>
          <div className={styles.featureLabel}>Featured edition</div>
          <h2 id="edition-feature-title" lang="es">Don Quijote<br /><i>de la Mancha</i></h2>
          <p className={styles.byline}>{featured.author}</p>
          <p className={styles.lede}>{featured.note}</p>
          <BookPreview book={featured} featured />
        </div>
        <div className={styles.plate}>
          <div className={styles.heroBook}>{jacket(featured, "(max-width: 580px) 32vw, 215px", true)}</div>
        </div>
      </article>

      <section className={styles.shelves} aria-label="Catalog shelves">
        <div className={styles.shelfBar}>
          <div className={styles.switcher} role="group" aria-label="Choose a shelf">
            {shelves.map((label) => (
              <button key={label} aria-pressed={shelf === label} aria-controls={listId} onClick={() => setShelf(label)}>{label}</button>
            ))}
          </div>
          <span className={styles.count} aria-live="polite">{filtered.length} {filtered.length === 1 ? "edition" : "editions"}</span>
        </div>

        {shelf === "All books" && (
          <div className={styles.filters}>
            <label className={styles.search}>
              <Search size={16} aria-hidden="true" />
              <input aria-label="Search titles and authors" placeholder="Search titles and authors" type="search" value={query} onChange={(event) => setQuery(event.target.value)} />
            </label>
            <select aria-label="Filter by genre" value={genre} onChange={(event) => setGenre(event.target.value)}>
              <option value="">All genres</option>
              {Array.from(new Set(books.map((book) => book.genre))).sort().map((item) => <option key={item}>{item}</option>)}
            </select>
          </div>
        )}

        <div id={listId} className={styles.grid}>
          {filtered.map((book) => <BookPreview key={book.id} book={book} />)}
        </div>
        {filtered.length === 0 && <p className={styles.empty}>No books match this search. <button onClick={() => { setQuery(""); setGenre(""); }}>Clear filters</button></p>}
      </section>
    </div>
  );
}
