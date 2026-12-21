import type { LoadedSection, ReadingView } from "../types/document";

// URLs, bookmarks and alignment payloads use immutable physical page numbers.
// Only the displayed folios, contents and navigation use the reading sequence.
export function readingSequence(total: number, view?: ReadingView | null) {
  const skip = new Set(view?.skip);
  const pages = Array.from({ length: total }, (_, i) => i + 1).filter(n => !skip.has(n));
  const count = pages.length;
  const indexOf = (physical: number) => {
    const i = pages.findIndex(n => n >= physical);
    return i < 0 ? Math.max(0, count - 1) : i;
  };
  function contents(sections: LoadedSection[]) {
    if (!skip.size) return sections;
    const folios = [0];
    for (let i = 1; i <= total; i++) folios.push(folios[i - 1] + Number(!skip.has(i)));
    return sections.flatMap(section => {
      const firstPageNumber = folios[section.firstPageNumber - 1] + 1;
      const lastPageNumber = folios[section.lastPageNumber];
      return firstPageNumber <= lastPageNumber ? [{ ...section, firstPageNumber, lastPageNumber }] : [];
    });
  }
  return { pages, count, indexOf, contents };
}
