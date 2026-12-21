"use client";

import { useState, useSyncExternalStore, type CSSProperties } from "react";
import { ArrowRight, BookOpen, Search, Star } from "lucide-react";

const categories = { sans: "Sans-serif", serif: "Serif", mono: "Mono" };
type Category = keyof typeof categories;
type Families = Record<Category, Record<string, string>>;

const storageKey = "babeling.fontFavorites";
function subscribe(update: () => void) {
  window.addEventListener(storageKey, update);
  window.addEventListener("storage", update);
  return () => {
    window.removeEventListener(storageKey, update);
    window.removeEventListener("storage", update);
  };
}

function readFavorites() {
  try { return localStorage.getItem(storageKey) ?? ""; } catch { return ""; }
}

function SansSample() {
  return (
    <div className="font-sans">
      <div className="flex items-center gap-5 border-b border-border pb-2 text-sm">
        <BookOpen size={17} />
        <span className="font-semibold text-index-blue">Library</span>
        <span>Browse</span>
        <span>Vocabulary</span>
      </div>
      <h3 className="type-page-title mt-5">Add a text</h3>
      <p className="type-ui-lead mt-2">Paste a passage or upload a book to start reading.</p>
      <div className="mt-4 flex items-center gap-2 border border-foreground/30 px-3 py-2 text-sm">
        <Search size={15} /> Search by title or author
      </div>
      <div className="mt-3 flex items-center justify-between gap-2">
        <span className="type-ui-instruction">PDF, EPUB or TXT</span>
        <span className="bg-index-blue px-4 py-2 text-sm font-semibold text-background">
          Choose file
        </span>
      </div>
    </div>
  );
}

function SerifSample() {
  return (
    <div className="font-serif">
      <h3 className="type-page-title-serif">The last train</h3>
      <p className="mt-4 text-xl leading-relaxed" lang="fr">
        À la gare, Émile ouvrit son livre. « Tu pars déjà ? » demanda sa sœur. Il sourit et tourna la
        page.
      </p>
      <div className="mt-5 border-t border-border pt-3">
        <p className="type-shelf-title">
          le départ <em className="text-lg">· departure</em>
        </p>
        <p className="type-book-title mt-2" lang="fr">
          Le Tour du monde en quatre-vingts jours
        </p>
        <p className="type-book-author mt-1">Jules Verne</p>
      </div>
    </div>
  );
}

function MonoSample() {
  return (
    <div className="font-mono">
      <div className="type-ui-label flex justify-between border-b border-foreground pb-2">
        <span>FR → EN</span>
        <span>PAGE 018 / 124</span>
      </div>
      <div className="type-metadata my-3 flex justify-between">
        <span>Chapter VIII</span>
        <span>14% · 06:42</span>
      </div>
      <div className="h-1 bg-foreground/10">
        <div className="h-full w-[14%] bg-index-blue" />
      </div>
      <div className="type-ui-label mt-6 flex justify-between">
        <span>VOCABULARY</span>
        <span>28 WORDS</span>
      </div>
      <div className="type-metadata my-3 flex justify-between">
        <span>New 08</span>
        <span>Learning 13</span>
        <span>Known 07</span>
      </div>
      <div className="type-ui-action flex items-center gap-2 border-t border-border pt-3 text-index-blue">
        Start review <ArrowRight size={15} />
      </div>
      <p className="mt-5 text-sm">0O 1Il | 0123456789 · à é ñ ß</p>
    </div>
  );
}

const samples = { sans: SansSample, serif: SerifSample, mono: MonoSample };

export default function FontComparison({ families }: { families: Families }) {
  const [category, setCategory] = useState<Category>("sans");
  const [onlyFavorites, setOnlyFavorites] = useState(false);
  const saved = useSyncExternalStore(subscribe, readFavorites, () => "");
  const favorites = new Set(saved.split("|").filter(Boolean));
  const entries = Object.entries(families[category]);
  const selected = entries.filter(([name]) => favorites.has(name));
  const visible = onlyFavorites ? selected : entries;
  const Sample = samples[category];

  function toggle(name: string) {
    if (favorites.has(name)) favorites.delete(name);
    else favorites.add(name);
    try { localStorage.setItem(storageKey, Array.from(favorites).join("|")); } catch { return; }
    window.dispatchEvent(new Event(storageKey));
  }

  return (
    <article className="mx-auto max-w-[76rem] px-4 py-8 sm:px-8">
      <h1 className="font-serif text-5xl tracking-tight">Typeface comparison</h1>
      <p className="mt-2 text-sm">
        Star your favorites to compare them side by side. Selections are saved in this browser.
      </p>
      <div className="sticky top-0 z-10 mt-5 flex flex-wrap items-center justify-between gap-2 border-b border-foreground bg-background py-2 text-sm">
        <div className="flex gap-4 sm:gap-7" role="group" aria-label="Font family">
          {(Object.keys(categories) as Category[]).map((key) => (
            <button
              key={key}
              aria-pressed={category === key}
              onClick={() => {
                setCategory(key);
                window.scrollTo(0, 0);
              }}
              className="cursor-pointer py-2 aria-pressed:font-semibold aria-pressed:text-index-blue aria-pressed:underline underline-offset-8"
            >
              {categories[key]} <span className="text-xs">{Object.keys(families[key]).length}</span>
            </button>
          ))}
        </div>
        <button
          aria-pressed={onlyFavorites}
          onClick={() => {
            setOnlyFavorites(!onlyFavorites);
            window.scrollTo(0, 0);
          }}
          className="flex cursor-pointer items-center gap-2 border border-current px-3 py-2 aria-pressed:bg-foreground aria-pressed:text-background"
        >
          <Star size={15} fill={onlyFavorites ? "currentColor" : "none"} /> Favorites ({selected.length})
        </button>
      </div>
      {!visible.length && (
        <p className="py-8">
          No favorites in this family yet.{" "}
          <button className="cursor-pointer underline" onClick={() => setOnlyFavorites(false)}>
            Show all fonts
          </button>
        </p>
      )}
      <div className="grid gap-x-8 sm:grid-cols-2 lg:grid-cols-3">
        {visible.map(([name, family]) => (
          <section key={name} aria-label={name} className="min-w-0 border-b border-foreground/40 pb-7">
            <div className="mb-5 flex items-center justify-between border-b border-border pt-3 text-index-blue">
              <h2 className="text-sm font-semibold">{name}</h2>
              <button
                aria-label={`Favorite ${name}`}
                aria-pressed={favorites.has(name)}
                onClick={() => toggle(name)}
                className="cursor-pointer p-3 hover:bg-index-blue/10"
              >
                <Star size={18} fill={favorites.has(name) ? "currentColor" : "none"} />
              </button>
            </div>
            <div style={{ [`--font-${category}`]: family } as CSSProperties}>
              <Sample />
            </div>
          </section>
        ))}
      </div>
    </article>
  );
}
