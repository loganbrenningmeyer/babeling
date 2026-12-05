export type GutendexBook = {
  id: number;
  title: string;
  authors: string[];
  translators?: string[];
  languages: string[];
  summaries: string[];
  downloadCount: number;
  // The import route selects these URLs from the upstream MIME-type map.
  epubUrl: string | null;
  coverUrl: string | null;
};

export type GutendexBooksResponse = {
  count: number;
  next: string | null;
  previous: string | null;
  page: number;
  books: GutendexBook[];
};

export type GutendexAuthorDTO = {
  name: string;
}

export type GutendexBookDTO = {
  id: number;
  title: string;
  authors: GutendexAuthorDTO[];
  languages: string[];
  summaries: string[];
  download_count: number;
  formats: Record<string, string | undefined>;
}

export type GutendexBooksResponseDTO = {
  count: number;
  next: string | null;
  previous: string | null;
  results: GutendexBookDTO[];
}

const generationalSuffix = /^(?:jr\.?|sr\.?|junior|senior|II|III|IV|V)$/i;
const lifeDates = /^(?:\d{3,4}\??[-–]\d{0,4}\??|[-–]\d{3,4})$/;

function displayPersonalName(value: string): string {
  const name = value.trim();
  const [family, given, ...qualifiers] = name.split(/\s*,\s*/);
  if (!family || !given || generationalSuffix.test(given) || lifeDates.test(given)) return name;

  // A comma can also introduce a title, affiliation, or another contributor.
  if (/^(?:king|queen|prince|princess|duke|duchess|earl|countess) of\b|^(?:and|active|approximately)\s/i.test(given)
    || /\b(?:university|society|association|committee|department|inc\.?|ltd\.?)$/i.test(family)
    || /^(?:inc|ltd|llc)\.?$/i.test(given)) return name;

  // A filing heading can include a fuller form of the given names in parentheses.
  // Keep the familiar byline, e.g. "Wells, H. G. (Herbert George)".
  const shortGiven = given.replace(/\s+\([^()]*\)$/, "");
  const suffixes = qualifiers.filter(part => generationalSuffix.test(part));
  if (qualifiers.some(part => !generationalSuffix.test(part) && !lifeDates.test(part)
    && !/^(?:condesa|conde|comtesse|comte|marquise|marquis) de$/i.test(part))) return name;

  return [shortGiven + " " + family, ...suffixes].join(", ");
}

export function displayGutenbergAuthor(name: string): string {
  return name.split(/\s*;\s*/).map(displayPersonalName).join("; ");
}
