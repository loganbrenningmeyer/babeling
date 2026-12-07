/** Choose among reading editions that already satisfy the active browse filters. */
export function defaultReadingLanguage(
  editions: Record<string, { references: string[] }>,
  matches: string[],
  source: string | null,
  target: string | null,
  original: string,
): string | undefined {
  const withReference = matches.filter(code => editions[code].references.includes(source ?? "en"));
  const choices = withReference.length ? withReference : matches;
  if (target && choices.includes(target)) return target;
  return choices.includes(original) ? original : choices[0];
}

/** Resolve the reference for a catalog edition, which always has at least one published pair. */
export function resolveReferenceLanguage(
  references: readonly string[],
  saved: string | null | undefined,
  preferred: string | null,
  current?: string,
): string {
  if (current && references.includes(current)) return current;
  if (saved && references.includes(saved)) return saved;
  const defaultReference = preferred || "en";
  return references.includes(defaultReference) ? defaultReference : references[0];
}
