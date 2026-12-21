"use client";

import { compareLanguages } from "@/types/languageOrder";
import { Fragment, useEffect, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { ChevronLeft, ChevronRight, ArrowRight } from "lucide-react";
import { useAuth } from "@clerk/nextjs";
import type { Book } from "@/app/(protected)/browse/Catalog";
import type { AlignmentPayload } from "@/app/(protected)/documents/feature/types/pageTranslation";
import { makeReaderSession } from "@/app/(protected)/documents/feature/lib/session";
import { studySelection } from "@/app/(protected)/documents/feature/lib/readerUnit";
import { annotate } from "@/app/(protected)/documents/feature/api/annotate";
import {
  makeAnnotateArgs,
  type AnnotateResponse,
} from "@/app/(protected)/documents/feature/types/annotate";
import { DefinitionPlayback } from "@/app/(protected)/documents/feature/components/Pronounce/DefinitionPlayback";
import { usePronunciation } from "@/app/hooks/usePronunciation";
import css from "./reader.module.css";

import {
  DictionaryCard,
  type DictionaryPage,
} from "@/app/(protected)/documents/feature/components/Annotate/DictionaryCard";
type Props = {
  books: Book[];
  book: Book;
  reading: string;
  reference: string;
  page: number;
  alignment: AlignmentPayload | null;
  entries: DictionaryPage | null;
};
const names = new Intl.DisplayNames(["en"], { type: "language" });
const letters = /\p{L}/u;

function Passage({
  alignment: a,
  entries,
  reading,
  reference,
}: {
  alignment: AlignmentPayload;
  entries: Props["entries"];
  reading: string;
  reference: string;
}) {
  const { isSignedIn } = useAuth();
  const player = usePronunciation();
  const [index, select] = useState<number | null>(() => {
    const i = a.src.words.findIndex(
      (word, i) =>
        word === "quelque" &&
        studySelection(a, true, i).form === "quelque chose"
    );
    return i < 0 ? null : i;
  });
  const [hover, setHover] = useState<number | null>(null);
  const [cards, setCards] = useState<
    Record<
      number,
      { result?: AnnotateResponse; error?: boolean }
    >
  >({});
  const sel = index === null ? null : studySelection(a, true, index);
  const key = sel?.ids[0] ?? -1;
  const card = cards[key];
  const [target, setTarget] = useState<number | null>(null);
  const [stars, setStars] = useState<Record<string, boolean>>({});
  const starKey = target === null ? "group-" + key : "word-" + target;
  const active = hover ?? index;
  const ids = active === null ? [] : studySelection(a, true, active).ids;
  const refs = active === null ? [] : (a.align.srcToTgt[active] ?? []);
  const cardElement = useRef<HTMLDivElement>(null);
  const clicked = useRef(false);
  useEffect(() => {
    if (clicked.current && index !== null)
      cardElement.current?.scrollIntoView({ block: "nearest" });
  }, [index]);
  async function explain() {
    if (index === null) return;
    if (card?.result) return;
    setCards((prev) => ({ ...prev, [key]: {} }));
    try {
      const session = makeReaderSession({
        srcText: "",
        tgtText: "",
        alignment: a,
      });
      const result = await annotate({
        dictionaryFirst: true,
        ...makeAnnotateArgs({
          session,
          srcLang: reading,
          tgtLang: reference,
          tgtIdx: index,
          isSwapped: true,
        }),
      });
      setCards((prev) => ({ ...prev, [key]: { result } }));
    } catch {
      setCards((prev) => ({ ...prev, [key]: { error: true } }));
    }
  }
  const busy = !!card && !card.result && !card.error;
  const panel = index !== null && (
    <div ref={cardElement}>
      <DictionaryCard
        key={index}
        demo
        isSignedIn={!!isSignedIn}
        alignment={a}
        swapped
        index={index}
        entries={entries}
        reading={reading}
        reference={reference}
        readingFontClass="font-serif"
        definition={card?.result?.definition}
        usage={card?.result?.usage}
        busy={busy}
        error={card?.error}
        saved={!!stars[starKey]}
        onBookmarkTarget={setTarget}
        onClose={() => select(null)}
        onExplain={() => explain()}
        onToggleBookmark={() => setStars(prev => ({ ...prev, [starKey]: !prev[starKey] }))}
      />
    </div>
  );
  function studyParagraph(par: number) {
    const words = a.src.parToWordIds[par] ?? [];
    const passage = (tokens: number[]) => (
      <p onMouseLeave={() => setHover(null)}>
        {tokens.map((i) => (
          <Fragment key={i}>
            {letters.test(a.src.words[i]) ? (
              <button
                type="button"
                data-active={ids.includes(i)}
                aria-pressed={sel?.ids.includes(i) ?? false}
                onMouseEnter={() => setHover(i)}
                onClick={() => {
                  setHover(null);
                  clicked.current = true;
                  select(i);
                }}
              >
                {a.src.words[i]}
              </button>
            ) : (
              a.src.words[i]
            )}
            {a.src.spaces[i]}
          </Fragment>
        ))}
      </p>
    );
    if (index === null || a.src.parIds[index] !== par) return passage(words);
    const next = words.findIndex(
      (i) => i > index && a.src.sentIds[i] !== a.src.sentIds[index]
    );
    return (
      <>
        {passage(next < 0 ? words : words.slice(0, next))}
        {panel}
        {next >= 0 && passage(words.slice(next))}
      </>
    );
  }
  const paragraphs = [...new Set([...a.src.parIds, ...a.tgt.parIds])].sort(
    (a, b) => a - b
  );
  return (
    <DefinitionPlayback.Provider value={{ player }}>
      <div className={css.grid}>
        <h2>{names.of(reading)}</h2>
        <h2>{names.of(reference)}</h2>
        {paragraphs.map((par) => (
          <Fragment key={par}>
            <div lang={reading}>{studyParagraph(par)}</div>
            <div lang={reference}>
              <p>
                {a.tgt.parToWordIds[par]?.map((i) => (
                  <Fragment key={i}>
                    <span data-active={refs.includes(i)}>{a.tgt.words[i]}</span>
                    {a.tgt.spaces[i]}
                  </Fragment>
                ))}
              </p>
            </div>
          </Fragment>
        ))}
      </div>
    </DefinitionPlayback.Provider>
  );
}

export default function Reader({
  book,
  books,
  page,
  alignment,
  entries,
  reading,
  reference,
}: Props) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const edition = book.editions[reading];
  function go(next: number, b = book, r = reading, ref = reference) {
    const lang = b.editions[r] ? r : Object.keys(b.editions)[0];
    const refs = b.editions[lang].references;
    const pair = new URLSearchParams({
      book: b.id,
      reading: lang,
      reference: refs.includes(ref) ? ref : refs[0],
      page: String(next),
    });
    start(() => router.push("/dictionary-first?" + pair));
  }
  return (
    <article className={css.reader}>
      <div className={css.toolbar}>
        <select
          aria-label="Book"
          value={book.id}
          onChange={(e) => go(1, books.find((b) => b.id === e.target.value)!)}
        >
          {books.map((b) => (
            <option key={b.id} value={b.id}>
              {(b.editions[reading] ?? Object.values(b.editions)[0]).title}
            </option>
          ))}
        </select>
        <select
          aria-label="Reading language"
          value={reading}
          onChange={(e) => go(1, book, e.target.value)}
        >
          {Object.keys(book.editions).sort(compareLanguages).map((lang) => (
            <option key={lang} value={lang}>
              {names.of(lang)}
            </option>
          ))}
        </select>
        <ArrowRight size={15} />
        <select
          aria-label="Reference language"
          value={reference}
          onChange={(e) => go(page, book, reading, e.target.value)}
        >
          {[...edition.references].sort(compareLanguages).map((lang) => (
            <option key={lang} value={lang}>
              {names.of(lang)}
            </option>
          ))}
        </select>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            go(Number(new FormData(e.currentTarget).get("page")));
          }}
        >
          <button
            type="button"
            disabled={page === 1 || pending}
            onClick={() => go(page - 1)}
            aria-label="Previous page"
          >
            <ChevronLeft size={19} />
          </button>
          <input
            type="number"
            aria-label="Page"
            name="page"
            required
            defaultValue={page}
            min={1}
            max={edition.totalPages}
          />{" "}
          / {edition.totalPages}
          <button
            type="button"
            disabled={page === edition.totalPages || pending}
            onClick={() => go(page + 1)}
            aria-label="Next page"
          >
            <ChevronRight size={19} />
          </button>
        </form>
      </div>
      <div className={css.note} role="status">
        <b>Dictionary first</b>{" "}
        {pending
          ? "Loading passage…"
          : "Click a word for V3 meanings. Explain or star to use AI. Stars last only on this page."}
      </div>
      {alignment?.src.words.length ? (
        <Passage {...{ entries, alignment, reading, reference }} />
      ) : (
        <p>
          No aligned text here.{" "}
          <button
            className={css.link}
            onClick={() => go(page === edition.totalPages ? 1 : page + 1)}
          >
            Try another page
          </button>
        </p>
      )}
    </article>
  );
}
