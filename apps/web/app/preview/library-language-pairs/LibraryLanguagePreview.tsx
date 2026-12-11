"use client";

import Image from "next/image";
import { useState } from "react";
import { ReadingMenu, readingKey, type ReadingPair, type SavedReading } from "@/app/(protected)/library/feature/components/ReadingMenu";
import { TileTitle } from "@/app/(protected)/library/feature/components/TileTitle";
import { LanguagePair } from "@/app/components/LanguagePair";
import caption from "@/app/components/ReadingCaption.module.css";
import readingGrid from "@/app/components/ReadingGrid.module.css";
import { useMessages } from "@/app/hooks/useMessages";
import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";

type Reading = ReadingPair & { page?: number };
type SampleBook = {
  title: string;
  author: string;
  cover: string;
  readings: Reading[];
};

// Each sample starts with its most recently read pair.
const books: SampleBook[] = [
  {
    title: "Frankenstein",
    author: "Mary Shelley",
    cover: "/catalog-covers/frankenstein.webp",
    readings: [
      { reading: "fr", reference: "en", page: 37 },
      { reading: "en", reference: "fr" },
      { reading: "es", reference: "en" },
      { reading: "en", reference: "es" },
      { reading: "de", reference: "en", page: 12 },
    ],
  },
  {
    title: "Arsène Lupin, gentleman-cambrioleur",
    author: "Maurice Leblanc",
    cover: "/catalog-covers/arsene-lupin-gentleman-cambrioleur.webp",
    readings: [
      { reading: "en", reference: "fr", page: 8 },
      { reading: "fr", reference: "en" },
      { reading: "es", reference: "fr" },
      { reading: "fr", reference: "es" },
    ],
  },
  {
    title: "Cuentos de la selva",
    author: "Horacio Quiroga",
    cover: "/catalog-covers/cuentos-de-la-selva.webp",
    readings: [
      { reading: "es", reference: "en", page: 17 },
      { reading: "en", reference: "es" },
      { reading: "es", reference: "fr" },
      { reading: "fr", reference: "es" },
    ],
  },
];

export function LibraryLanguagePreview() {
  return (
    <ul className={readingGrid.grid} aria-label="Sample saved texts">
      {books.map(book => <SampleTile key={book.cover} book={book} />)}
    </ul>
  );
}

function SampleTile({ book }: { book: SampleBook }) {
  const { library } = useMessages();
  const [saved, setSaved] = useState<SavedReading[]>(() => book.readings.flatMap(({ page, ...pair }) =>
    page === undefined ? [] : [{ ...pair, page }]
  ));
  const [active, setActive] = useState(saved[0]);

  function choose(pair: ReadingPair) {
    const existing = saved.find(option => readingKey(option) === readingKey(pair));
    const selected = existing ?? { ...pair, page: 1 };
    if (!existing) setSaved([...saved, selected]);
    setActive(selected);
  }

  return (
    <li className="relative isolate min-w-0">
      <div className="relative">
        <span className="relative block aspect-[2/3] w-full bg-muted">
          <Image src={book.cover} alt="" fill unoptimized className="object-cover" />
        </span>
        <ReadingMenu cover title={book.title} current={active} saved={saved} available={book.readings} onChoose={choose} />
      </div>
      <Dialog>
        <h2 className={`${caption.title} type-book-title`}>
          <DialogTrigger asChild>
            <button type="button" aria-label={library.continueReading + " " + book.title}
              className="block w-full text-start decoration-1 underline-offset-2 hover:underline after:absolute after:inset-0 after:z-10 after:content-[''] focus-visible:underline focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-index-blue">
              <span className="relative block"><TileTitle title={book.title} /></span>
            </button>
          </DialogTrigger>
        </h2>
        <DialogContent className="rounded-none sm:max-w-sm">
          <DialogTitle className="pr-5 font-serif text-xl italic">{book.title}</DialogTitle>
          <LanguagePair reading={active.reading} reference={active.reference} />
          <DialogDescription>Reader preview · Page {active.page}</DialogDescription>
        </DialogContent>
      </Dialog>
      <p className={`${caption.author} type-book-author line-clamp-2`}>{book.author}</p>
    </li>
  );
}
