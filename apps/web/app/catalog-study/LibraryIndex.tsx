"use client";

import Image from "next/image";
import { useState } from "react";
import { ChevronDown, ChevronRight, Search, X } from "lucide-react";
import { books, type Book } from "./catalog";
import { CatalogControls } from "./CatalogControls";
import styles from "./LibraryIndex.module.css";

type Collection = "All titles" | "Short reads" | "Spanish originals";
const collections: Collection[] = ["All titles", "Short reads", "Spanish originals"];
const genres = [...new Set(books.map((book) => book.genre))].sort();

function inCollection(book: Book, collection: Collection) {
  if (collection === "Short reads") return book.short;
  if (collection === "Spanish originals") return book.original === "Spanish";
  return true;
}

function searchText(value: string) {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase().trim();
}

function EditionDetails({ book, mobile = false }: { book: Book; mobile?: boolean }) {
  return (
    <section className={mobile ? styles.mobileDetails : styles.details} aria-label={`Edition details for ${book.title}`}>
      {!mobile && <h2 className={styles.detailHeading}>Edition details</h2>}
      <div className={styles.jacketMat}>
        <Image className={styles.fullJacket} src={book.cover} alt={`Cover of ${book.title}`} width={200} height={295} unoptimized />
      </div>
      <div className={styles.detailBody}>
        <h3 lang="es">{book.title}</h3>
        <p className={styles.byline}>{book.author}</p>
        <p className={styles.note}>{book.note}</p>
        <dl className={styles.facts}>
          <div><dt>Genre</dt><dd>{book.genre}</dd></div>
          <div><dt>Original language</dt><dd>{book.original}</dd></div>
          <div><dt>Reading language</dt><dd>Spanish</dd></div>
        </dl>
      </div>
    </section>
  );
}

export default function LibraryIndex() {
  const [query, setQuery] = useState("");
  const [collection, setCollection] = useState<Collection>("All titles");
  const [genre, setGenre] = useState("");
  const [selectedId, setSelectedId] = useState(books.find((book) => book.id === "don-quijote")?.id ?? books[0]?.id);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const normalizedQuery = searchText(query);
  const matches = books
    .filter((book) => inCollection(book, collection) && (!genre || book.genre === genre) &&
      searchText(`${book.title} ${book.author}`).includes(normalizedQuery))
    .sort((a, b) => a.title.localeCompare(b.title, "es"));
  const selected = matches.find((book) => book.id === selectedId) ?? matches[0];

  function selectBook(book: Book) {
    setSelectedId(book.id);
    setExpandedId(expandedId === book.id ? null : book.id);
  }

  function resetFilters() {
    setQuery("");
    setGenre("");
    setCollection("All titles");
  }

  return (
    <article className={styles.index}>
      <div className={styles.spread}>
        <header className={styles.masthead}>
          <h1>Catalog <em>index</em></h1>
          <CatalogControls />
        </header>
        <div className={styles.browseBar}>
          <nav aria-label="Catalog collections" className={styles.collections}>
            {collections.map((name) => (
              <button type="button" key={name} aria-label={name} aria-pressed={name === collection}
                onClick={() => setCollection(name)}>
                {name}<span>{books.filter((book) => inCollection(book, name)).length}</span>
              </button>
            ))}
          </nav>
          <div className={styles.genreControl}>
            <select aria-label="Filter by genre" value={genre} onChange={(event) => setGenre(event.target.value)}>
              <option value="">All genres</option>
              {genres.map((name) => <option key={name}>{name}</option>)}
            </select>
            <ChevronDown size={14} aria-hidden="true" />
          </div>
        </div>
        <div className={styles.columns}>
          <section className={styles.register} aria-label="Title register">
            <div className={styles.searchLine}>
              <label className={styles.search}>
                <Search size={17} strokeWidth={1.6} aria-hidden="true" />
                <input aria-label="Search by title or author" type="text" value={query} onChange={(event) => setQuery(event.target.value)}
                  placeholder="Search by title or author" />
              </label>
              {query && <button type="button" aria-label="Clear search" onClick={() => setQuery("")}><X size={16} /></button>}
            </div>
            <div className={styles.registerHead}>
              <h2>Titles A–Z</h2>
              <span role="status">{matches.length} {matches.length === 1 ? "edition" : "editions"}</span>
            </div>
            {matches.length ? (
              <ul className={styles.rows}>
                {matches.map((book) => (
                  <li key={book.id}>
                    <button type="button" className={styles.row} data-selected={selected?.id === book.id} data-expanded={expandedId === book.id}
                      aria-label={`Show edition details for ${book.title}, ${book.author}`}
                      onClick={() => selectBook(book)}>
                      <Image className={styles.thumb} src={book.cover} alt="" width={39} height={58} unoptimized />
                      <span className={styles.entry}><span lang="es" className={styles.title}>{book.title}</span>
                        <span className={styles.author}>{book.author}</span></span>
                      <span className={styles.rowGenre}>{book.genre}</span>
                      <ChevronRight size={15} className={styles.inspect} aria-hidden="true" />
                    </button>
                    {expandedId === book.id && <EditionDetails book={book} mobile />}
                  </li>
                ))}
              </ul>
            ) : (
              <div className={styles.empty}>
                <p>No matching titles</p>
                <button type="button" onClick={resetFilters}>Clear filters</button>
              </div>
            )}
          </section>
          {selected && <EditionDetails book={selected} />}
        </div>
      </div>
    </article>
  );
}
