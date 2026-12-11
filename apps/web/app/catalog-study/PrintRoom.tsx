"use client";

import { useRef, useState } from "react";
import Image from "next/image";
import { Search, X } from "lucide-react";

import { books, type Book } from "./catalog";
import { PrintRoomPoster } from "./PrintRoomPoster";
import { CatalogControls } from "./CatalogControls";
import styles from "./PrintRoom.module.css";

const shelves = ["All books", "Short reads", "Spanish originals"] as const;
type Shelf = (typeof shelves)[number];

function normalize(value: string) {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}

const originals = books.filter(book => book.original === "Spanish");
const posterBooks = [
  originals.find(book => book.id === "leyendas"),
  originals.find(book => book.id === "cuentos-de-la-selva"),
].filter((book): book is Book => Boolean(book));

function Cover({ book, sizes, priority = false }: { book: Book; sizes: string; priority?: boolean }) {
  return <Image fill src={book.cover} alt="" sizes={sizes} priority={priority} unoptimized />;
}

export default function PrintRoom() {
  const [shelf, setShelf] = useState<Shelf>("All books");
  const [query, setQuery] = useState("");
  const [selectedBook, setSelectedBook] = useState<Book | null>(null);
  const detail = useRef<HTMLDialogElement>(null);
  const results = useRef<HTMLElement>(null);
  const search = normalize(query);
  const visibleBooks = books.filter(book =>
    (shelf !== "Short reads" || book.short)
    && (shelf !== "Spanish originals" || book.original === "Spanish")
    && (!search || normalize([book.title, book.author, book.genre].join(" ")).includes(search))
  );

  function browseOriginals() {
    setShelf("Spanish originals");
    setQuery("");
    results.current?.focus({ preventScroll: true });
    results.current?.scrollIntoView({ block: "start" });
  }

  function showBook(book: Book) {
    setSelectedBook(book);
    detail.current?.showModal();
  }

  return <div className={styles.page} data-page-style="paper">
    <header className={styles.masthead}>
      <h1>Catalog</h1>
      <CatalogControls />
    </header>

    <PrintRoomPoster language="Spanish" label="Featured collection" jackets={posterBooks} onBrowse={browseOriginals} />

    <section ref={results} tabIndex={-1} className={styles.library} aria-labelledby="print-library-title">
      <div className={styles.libraryHead}>
        <h2 id="print-library-title">Browse the catalog</h2>
        <label className={styles.search}>
          <Search aria-hidden="true" size={16} />
          <input type="search" value={query} aria-label="Search by title, author, or genre"
            placeholder="Title, author, or genre" onChange={event => setQuery(event.target.value)} />
        </label>
      </div>
      <div className={styles.tools}>
        <div className={styles.filters} role="group" aria-label="Collections">
          {shelves.map(option => <button key={option} type="button" aria-pressed={shelf === option}
            onClick={() => setShelf(option)}>{option}</button>)}
        </div>
        <span className={styles.total} aria-live="polite">{visibleBooks.length} {visibleBooks.length === 1 ? "book" : "books"}</span>
      </div>
      {visibleBooks.length > 0 ? <ul className={styles.grid}>
        {visibleBooks.map(book => <li key={book.id}>
          <button type="button" className={styles.book} onClick={() => showBook(book)}
            aria-label={`View ${book.title} by ${book.author}`}>
            <span className={styles.cover}><Cover book={book} sizes="(max-width: 600px) 44vw, (max-width: 900px) 25vw, 190px" /></span>
            <span className={styles.bookTitle} lang="es">{book.title}</span>
            <span className={styles.author}>{book.author}</span>
          </button>
        </li>)}
      </ul> : <div className={styles.empty}>
        <p>No books match this search.</p>
        <button onClick={() => { setQuery(""); setShelf("All books"); }}>Show all books</button>
      </div>}
    </section>
    <dialog ref={detail} className={styles.detail} aria-labelledby="print-book-title"
      onClick={event => { if (event.target === event.currentTarget) detail.current?.close(); }}>
      {selectedBook && <div className={styles.detailInner}>
        <button type="button" autoFocus aria-label="Close book details" className={styles.close}
          onClick={() => detail.current?.close()}><X size={19} aria-hidden="true" /></button>
        <div className={styles.detailCover}><Cover book={selectedBook} sizes="160px" /></div>
        <div>
          <p className={styles.detailGenre}>{selectedBook.genre}</p>
          <h2 id="print-book-title" lang="es">{selectedBook.title}</h2>
          <p className={styles.detailAuthor}>{selectedBook.author}</p>
          <p className={styles.detailNote}>{selectedBook.note}</p>
          <div className={styles.metadata}>Original language <strong>{selectedBook.original}</strong></div>
        </div>
      </div>}
    </dialog>
  </div>;
}
