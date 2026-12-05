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
