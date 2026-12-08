// Shared fallback for reading suggestions across all supported text languages.
const recommendationOrder: readonly string[] = ["en", "es", "fr", "de", "it"];

export function rankedLanguages(languages: readonly string[]): string[] {
  return [
    ...recommendationOrder.filter(code => languages.includes(code)),
    ...languages.filter(code => !recommendationOrder.includes(code)),
  ];
}

/** Choose among the editions available for this selection. */
export function defaultReadingLanguage(
  editions: Record<string, { references: string[] }>,
  languages: string[],
  preferredReference: string | null,
  preferredReading: string | null,
  original: string,
): string | undefined {
  const withReference = languages.filter(code => editions[code].references.includes(preferredReference ?? "en"));
  const choices = withReference.length ? withReference : languages;
  const readingChoices = preferredReference ? choices : languages;
  if (preferredReading && readingChoices.includes(preferredReading)) return preferredReading;
  return choices.includes(original) ? original : rankedLanguages(choices)[0];
}

/** Resolve the reference for a catalog edition, which always has at least one published pair. */
export function resolveReferenceLanguage(
  references: readonly string[],
  saved: string | null | undefined,
  preferred: string | null,
  current?: string,
): string {
  if (current && references.includes(current)) return current;
  if (preferred && references.includes(preferred)) return preferred;
  if (saved && references.includes(saved)) return saved;
  return rankedLanguages(references)[0];
}
