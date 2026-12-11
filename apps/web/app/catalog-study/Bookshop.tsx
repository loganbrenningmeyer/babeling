"use client";

import { useState } from "react";
import Image from "next/image";
import { ArrowDown, Search } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { CatalogControls } from "./CatalogControls";
import { books, type Book } from "./catalog";
import styles from "./Bookshop.module.css";

const genres = [...new Set(books.map(book => book.genre))].sort();
const shortShelf = ["cuentos-de-la-selva", "christmas-carol", "jekyll-and-hyde", "alice-in-wonderland"];
const fold = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

function Jacket({ book, priority = false }: { book: Book; priority?: boolean }) {
  return <Dialog>
    <DialogTrigger className={styles.book}>
      <Image src={book.cover} width={360} height={536} sizes="(max-width: 620px) 45vw, 23vw" alt="" priority={priority} />
      <span className={styles.title} lang="es">{book.title}</span>
      <span className={styles.author}>{book.author}</span>
    </DialogTrigger>
    <DialogContent className="rounded-none sm:max-w-xl">
      <div className={styles.details}>
        <Image src={book.cover} alt="" width={160} height={238} />
        <div>
          <p className={styles.folio}>{book.genre}</p>
          <DialogTitle className="mt-3 font-serif text-3xl font-normal" lang="es">{book.title}</DialogTitle>
          <p className="mt-2 text-sm">{book.author}</p>
          <DialogDescription className="mt-5 leading-relaxed">{book.note}</DialogDescription>
          <p className="mt-5 text-xs">Spanish edition · {book.original} original</p>
        </div>
      </div>
    </DialogContent>
  </Dialog>;
}

export default function Bookshop() {
  const [query, setQuery] = useState("");
  const [genre, setGenre] = useState("");
  const filtered = books.filter(book => (!genre || book.genre === genre) && fold(book.title + " " + book.author).includes(fold(query.trim())));
  return <article className={styles.page}>
    <header className={styles.header}>
      <h1>Catalog</h1>
      <CatalogControls />
    </header>
    <section className={styles.lead} aria-labelledby="original-shelf">
      <div className={styles.shelfHead}><div>
        <h2 id="original-shelf">Originally in Spanish</h2>
      </div><a href="#all-editions">Browse all <ArrowDown size={14} /></a></div>
      <div className={styles.grid}>{books.filter(b => b.original === "Spanish").map(book => <Jacket key={book.id} book={book} priority />)}</div>
    </section>
    <section className={styles.section} aria-labelledby="short-shelf">
      <div className={styles.shelfHead}><div><h2 id="short-shelf">Short reads</h2><p className={styles.sub}>Novellas and stories to read one sitting at a time.</p></div></div>
      <div className={styles.grid}>{shortShelf.map(id => <Jacket key={id} book={books.find(b => b.id === id)!} />)}</div>
    </section>
    <section className={styles.section} id="all-editions" aria-labelledby="browse-heading">
      <div className={styles.shelfHead}><div><h2 id="browse-heading">Browse all</h2><p className={styles.sub} aria-live="polite">{filtered.length} {filtered.length === 1 ? "edition" : "editions"}</p></div>
        <div className={styles.filters}><label><Search size={15}/><input type="search" aria-label="Search titles or authors" placeholder="Title or author" value={query} onChange={e => setQuery(e.target.value)} /></label>
        <select aria-label="Genre" value={genre} onChange={e => setGenre(e.target.value)}><option value="">All genres</option>{genres.map(g => <option key={g}>{g}</option>)}</select></div>
      </div>
      {filtered.length ? <div className={styles.grid}>{filtered.map(book => <Jacket key={book.id} book={book} />)}</div> : <div className={styles.empty}>No matching editions. <button onClick={() => {setQuery(""); setGenre("");}}>Clear filters</button></div>}
    </section>
  </article>;
}
