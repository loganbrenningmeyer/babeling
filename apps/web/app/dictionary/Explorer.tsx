"use client";

import { compareLanguages, enabledLanguages } from "@/types/languageOrder";
import { timedFetch } from "../../lib/timedFetch";
import { useRouter, useSearchParams } from "next/navigation";
import { useMemo, useRef } from "react";
import useSWR from "swr";
import { ChevronLeft, ChevronRight, Search, ArrowRight } from "lucide-react";
import styles from "./dictionary.module.css";

type Metadata = {
  reader: string;
  improved: boolean;
  languages: string[];
};
type Entry = {
  spelling?: string;
  otherPos?: boolean;
  sourceId?: number;
  line?: number;
  sounds?: { ipa: string; tags?: string[]; form?: string }[];
  lemma: string;
  pos: string;
  edition: string | null;
  ipa: string | null;
  senses: {
    gloss: string;
    tags: string[];
    examples: string[];
    path?: string[];
    translations?: (string | null)[];
  }[];
};
type Lookup = {
  word: string;
  related?: { lemma: string; kind: string }[];
  unindexed?: {
    spelling: string;
    pos: string;
    edition: string;
    line: number;
    glosses: string[][];
  }[];
  exclusions?: Record<string, number>;
  forms: {
    via?: string;
    lemma: string;
    pos: string | null;
    ipa: string | null;
  }[];
  entries: Entry[];
  preview: { gloss: string; lemma: string; pos_form: string } | null;
  candidates: { senses?: unknown[] }[];
};
type Result = {
  words: string[];
  page: number;
  more: boolean;
  lookups: Lookup[];
};

// The earlier dictionary was built for these five only.
const previousLanguages: readonly string[] = ["en", "es", "fr", "de", "it"];
const readerLanguages: readonly string[] = enabledLanguages("dictionaryExplorer");
const names = new Intl.DisplayNames(["en"], {
  type: "language",
  fallback: "none",
});
function nameOf(code: string | null) {
  if (!code) return "Unknown";
  try {
    return names.of(code) || code;
  } catch {
    return code;
  }
}
async function load(url: string) {
  const response = await timedFetch(url);
  const data = await response.json();
  if (!response.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Check the search or page number."
    );
  return data;
}

function previewReason(item: Lookup) {
  if (!item.entries.length)
    return item.forms.length
      ? "The form points to a lemma with no stored definition."
      : "No headword or form mapping matches this spelling.";
  if (!item.candidates.length) return "No candidate matches the spelling and form evidence.";
  return "The reader waits for the model to choose a sense in context.";
}

function Article({
  item,
  lang,
  reference,
  open,
}: {
  item: Lookup;
  lang: string;
  reference: string;
  open: (word: string) => void;
}) {
  const preview = item.preview;
  const diagnostics = useRef<HTMLElement>(null);
  return (
    <article className={styles.article}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <h2 lang={lang}>{item.word}</h2>
        <button
          className="mb-2 font-mono text-xs text-index-blue hover:underline"
          onClick={() => diagnostics.current?.focus()}
        >
          Reader preview ↓
        </button>
      </div>
      {item.forms.map((f, i) => (
        <div className={styles.mapping} key={i}>
          <span>Form of</span>{" "}
          <button onClick={() => open(f.lemma)} lang={lang}>
            {f.lemma}
          </button>{" "}
          {f.pos} {f.via && <span> via {f.via} </span>}{" "}
          {f.ipa && <>/{f.ipa}/</>}
        </div>
      ))}
      {!item.entries.length && (
        <p className="my-4">
          No definition found. Check accents, apostrophes and the selected
          language.
        </p>
      )}
      {item.related?.map(({ lemma, kind }) => (
        <div className={styles.mapping} key={JSON.stringify([lemma, kind])}>
          <span>Related · {kind}</span>{" "}
          <button onClick={() => open(lemma)}>{lemma}</button>
        </div>
      ))}
      {!!item.unindexed?.length && (
        <details className="my-3 text-sm text-muted-foreground">
          <summary>
            Source records without a standalone definition (
            {item.unindexed.length})
          </summary>
          {item.unindexed.map((r) => (
            <p key={r.edition + r.line}>
              {r.spelling} · {r.pos} · {r.edition} edition, line{" "}
              {r.line.toLocaleString("en-US")}
              <br />
              {r.glosses
                .map((g) => g.join(" › "))
                .filter(Boolean)
                .join(" · ") || "No source gloss"}
            </p>
          ))}
        </details>
      )}
      {item.entries.map((entry) => (
        <section
          className={styles.entry}
          key={JSON.stringify([
            entry.lemma,
            entry.pos,
            entry.edition,
            entry.sourceId,
          ])}
        >
          <header>
            <h3>
              <b lang={lang}>{entry.spelling || entry.lemma}</b>{" "}
              <i>{entry.pos}</i> {entry.ipa && <span>/{entry.ipa}/</span>}
            </h3>
            <span className={styles.edition}>{nameOf(entry.edition)}</span>
          </header>
          {entry.otherPos && (
            <p className="text-muted-foreground text-sm">
              This part of speech is not directly linked to the clicked form.
            </p>
          )}
          <ol>
            {entry.senses.map((sense, i) => (
              <li key={i}>
                {sense.tags?.length > 0 && (
                  <small>{sense.tags.join(" · ")}</small>
                )}
                {sense.path && sense.path.length > 1 && (
                  <small>{sense.path.slice(0, -1).join(" › ")}</small>
                )}
                <span lang={entry.edition ?? undefined}>{sense.gloss}</span>
                {sense.examples?.map((text, j) => (
                  <blockquote key={j} lang={lang}>
                    {text}
                    {sense.translations?.[j] && (
                      <span
                        className="block font-sans text-sm not-italic text-muted-foreground"
                        lang={entry.edition ?? undefined}
                      >
                        {sense.translations[j]}
                      </span>
                    )}
                  </blockquote>
                ))}
              </li>
            ))}
          </ol>
          {entry.line && (
            <details className="text-sm text-muted-foreground">
              <summary>
                Source · {entry.edition} edition, line{" "}
                {entry.line.toLocaleString("en-US")}
              </summary>
              <p>
                Record {entry.sourceId} · Indexed as {entry.lemma}
              </p>
              {entry.sounds?.map((sound, i) => (
                <p key={i}>
                  {sound.form} {sound.ipa} {sound.tags?.join(", ")}
                </p>
              ))}
            </details>
          )}
        </section>
      ))}
      <aside className={styles.diagnostic} ref={diagnostics} tabIndex={-1}>
        <h3>
          Reader preview <ArrowRight size={14} /> {nameOf(reference)}
        </h3>
        <p>
          <strong>
            {preview?.gloss
              ? "Instant definition"
              : preview
                ? "Metadata only"
                : "No preview"}
          </strong>{" "}
          · {previewReason(item)}
        </p>
        {(preview?.lemma || preview?.pos_form) && (
          <p className="text-muted-foreground">
            Shared fields ·{" "}
            {[preview.lemma, preview.pos_form].filter(Boolean).join(" · ")}
          </p>
        )}
        {item.exclusions && Object.keys(item.exclusions).length > 0 && (
          <p>
            Filtered source records ·{" "}
            {Object.entries(item.exclusions)
              .map(([k, n]) => k + " (" + n + ")")
              .join(", ")}
          </p>
        )}
        <details>
          <summary>
            Dictionary candidates ({item.candidates.length} shown)
          </summary>
          <p>Up to ten senses per entry. No model call is made here.</p>
          <pre>{JSON.stringify(item.candidates, null, 2)}</pre>
        </details>
      </aside>
    </article>
  );
}

export default function Explorer() {
  const router = useRouter();
  const params = useSearchParams();
  const source =
    params.get("source") === "improved"
      ? "improved"
      : "reader";
  const supported = source === "reader" ? readerLanguages : previousLanguages;
  const lang = params.get("lang") || "fr";
  const reference = params.get("reference") || "en";
  const word = params.get("word") || "";
  const prefix =
    params.get("prefix") ?? (word || (lang === "ar" ? "ا" : supported.includes(lang) ? "a" : ""));
  const page = params.get("page") || "1";
  const view = params.get("view") === "page" ? "page" : "word";
  const state = { source, lang, reference, prefix, word, page, view };
  function go(update: Partial<typeof state>) {
    if (window.scrollY > 240) window.scrollTo(0, 0);
    router.push("/dictionary?" + new URLSearchParams({ ...state, ...update }), {
      scroll: false,
    });
  }
  function find(value: string) {
    const q = value.trim();
    go({ word: q, prefix: q.toLowerCase(), page: "1", view: "word" });
    window.scrollTo(0, 0);
  }
  function jump(value: string) {
    go({ prefix: value, word: "", page: "1" });
  }
  const {
    data: meta,
    error: metaError,
    mutate: retryMeta,
  } = useSWR<Metadata>("/api/dictionary?meta=1&source=" + source, load);
  const { data, error, isLoading, mutate } = useSWR<Result>(
    "/api/dictionary?" + new URLSearchParams(state),
    load
  );
  const languages = useMemo(
    () =>
      (meta?.languages ?? [])
        .filter((code) => !supported.includes(code))
        .map((code) => ({ code, name: nameOf(code) }))
        .sort((a, b) => compareLanguages(a.code, b.code) || a.name.localeCompare(b.name)),
    [meta, supported]
  );
  const selected = data?.lookups[0];
  const otherOptions = useMemo(
    () =>
      languages.map(({ code, name }) => (
        <option key={code} value={code}>
          {name} · {code}
        </option>
      )),
    [languages]
  );
  const alphabet = lang === "ar" ? "ءآأإابتثجحخدذرزسشصضطظعغفقكلمنهوي" :
    "abcdefghijklmnopqrstuvwxyz" +
    ((
      {
        fr: "àâæçéèêëîïôœùûüÿ",
        es: "áéíñóúü",
        de: "äöüß",
        it: "àèéìòù",
      } as Record<string, string>
    )[lang] ?? "");
  return (
    <div className={styles.shell}>
      <header className={styles.top}>
        <h1>Dictionary</h1>
        <label>
          Database
          <select
            value={source}
            onChange={(e) =>
              go({
                source: e.target.value,
                ...(e.target.value === "improved" && reference === "ar" ? { reference: "en" } : {}),
                ...(e.target.value === "improved" && !previousLanguages.includes(lang)
                  ? { lang: "fr", word: "", prefix: "a", page: "1" }
                  : {}),
              })
            }
          >
            <option value="improved" disabled={!meta?.improved}>
              Improved · five languages
            </option>
            <option value="reader">Reader · {meta?.reader ?? "current"}</option>
          </select>
        </label>
      </header>
      <div className={styles.bar}>
        <label>
          Dictionary language
          <select
            value={lang}
            onChange={(e) =>
              go({
                lang: e.target.value,
                word: "",
                prefix: e.target.value === "ar" ? "ا" : supported.includes(e.target.value) ? "a" : "",
                page: "1",
              })
            }
          >
            {supported.map((code) => (
              <option key={code} value={code}>
                {nameOf(code)}
              </option>
            ))}
            <optgroup label="All other dictionaries">{otherOptions}</optgroup>
          </select>
        </label>
        <label>
          Reference language
          <select
            value={reference}
            onChange={(e) => go({ reference: e.target.value })}
          >
            {supported.map((code) => (
              <option key={code} value={code}>
                {nameOf(code)}
              </option>
            ))}
          </select>
        </label>
        <form
          className={styles.search}
          onSubmit={(event) => {
            event.preventDefault();
            find(String(new FormData(event.currentTarget).get("q")));
          }}
        >
          <label>
            Look up a word or inflection
            <input
              key={JSON.stringify([lang, prefix, word])}
              type="search"
              name="q"
              maxLength={256}
              defaultValue={word || (prefix.length > 1 ? prefix : "")}
              placeholder="Search the dictionary…"
            />
          </label>
          <button aria-label="Search">
            <Search size={19} />
          </button>
        </form>
      </div>
      <nav className={styles.alpha} aria-label="Browse by first letter">
        {["", ...alphabet].map((char) => (
          <button
            key={char}
            aria-pressed={prefix === char}
            onClick={() => jump(char)}
          >
            {char === "ß" ? "ẞ" : char.toUpperCase() || "All"}
          </button>
        ))}
      </nav>
      {(error || metaError) && (
        <p role="alert" className="my-6">
          {(error || metaError).message}{" "}
          <button
            className="underline"
            onClick={() => {
              void retryMeta().catch(() => {});
              void mutate().catch(() => {});
            }}
          >
            Retry
          </button>
        </p>
      )}
      {isLoading && (
        <p role="status" className="my-8">
          Looking up {word || nameOf(lang)}…
        </p>
      )}
      {data && (
        <div className={styles.spread}>
          <section className={styles.index}>
            <div className={styles.mode}>
              <button
                aria-pressed={view === "word"}
                onClick={() => go({ view: "word" })}
              >
                One word
              </button>
              <button
                aria-pressed={view === "page"}
                onClick={() => go({ view: "page" })}
              >
                Full page
              </button>
            </div>
            <div className={styles.pager}>
              <button
                aria-label="Previous page"
                disabled={data.page <= 1}
                onClick={() => go({ page: String(data.page - 1), word: "" })}
              >
                <ChevronLeft size={19} />
              </button>
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  go({
                    page: String(new FormData(event.currentTarget).get("page")),
                    word: "",
                  });
                }}
              >
                <label>
                  Page{" "}
                  <input
                    key={page}
                    name="page"
                    type="number"
                    min={1}
                    max={1000000}
                    required
                    defaultValue={data.page}
                  />
                </label>
              </form>
              <button
                aria-label="Next page"
                disabled={!data.more}
                onClick={() => go({ page: String(data.page + 1), word: "" })}
              >
                <ChevronRight size={19} />
              </button>
            </div>
            {!data.words.length && (
              <p className="p-4 text-sm text-muted-foreground">
                {selected?.forms.length
                  ? "This form is indexed under its lemma."
                  : "No headwords on this page."}{" "}
                <button className="underline" onClick={() => jump("")}>
                  Browse all
                </button>
              </p>
            )}
            <div
              key={JSON.stringify([lang, prefix, page])}
              className={styles.words}
              lang={lang}
            >
              {data.words.map((head) => (
                <button
                  key={head}
                  aria-current={view === "word" && head === selected?.word}
                  onClick={() => go({ word: head, view: "word" })}
                >
                  {head}
                </button>
              ))}
            </div>
          </section>
          <div className="min-w-0">
            {data.lookups.map((item) => (
              <Article
                key={JSON.stringify([item.word, lang, source, reference])}
                item={item}
                lang={lang}
                reference={reference}
                open={find}
              />
            ))}
            {view === "page" && data.more && (
              <button
                className="mb-6 w-full border-t pt-4 font-mono text-sm text-index-blue"
                onClick={() => {
                  go({ page: String(data.page + 1), word: "" });
                  window.scrollTo(0, 0);
                }}
              >
                Next page →
              </button>
            )}
          </div>
        </div>
      )}
      <footer>
        Wiktionary via{" "}
        <a href="https://kaikki.org/dictionary/rawdata.html">Kaikki</a> ·
        Headwords in SQLite sort order · Exact spelling and accents
      </footer>
    </div>
  );
}
