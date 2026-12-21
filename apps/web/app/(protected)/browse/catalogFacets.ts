import catalog from "@/lib/catalogLabels.json";

export const forms = catalog.forms;
export const genres = catalog.genres;

export function browseFacets(book: { id: string; form?: string | null; genres: string[] }) {
  // Once migrated, the catalog response supersedes the pre-migration preview.
  if (book.form) return { form: book.form, genres: book.genres };
  const works: Record<string, { form: string; genres: string[] }> = catalog.works;
  if (Object.hasOwn(works, book.id)) return works[book.id];
  const form = forms.find(value => book.genres.includes(value)) ?? null;
  const labels = book.genres.filter(value => value !== form && value !== "French literature");
  return { form, genres: labels.length ? labels : ["Other"] };
}

export function isForm(value: string): boolean {
  return forms.some(form => form === value);
}

export type BrowseSelection = { form?: string; genre?: string };

export function matchesFacets(book: { form?: string | null; genres: string[] }, { form, genre }: BrowseSelection) {
  return (!form || book.form === form) && (!genre || book.genres.includes(genre));
}
