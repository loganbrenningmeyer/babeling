// These catalog bylines have a compound surname or shared surname.
const catalogHeadings = new Map([
  ["Miguel de Cervantes Saavedra", "Cervantes Saavedra, Miguel de"],
  ["Jacob and Wilhelm Grimm", "Grimm, Jacob and Wilhelm"],
]);

function authorHeading(author: string | null) {
  const name = author?.split(";", 1)[0].trim() ?? "";
  const catalogHeading = catalogHeadings.get(name);
  if (catalogHeading) return catalogHeading;

  const [first, second] = name.split(/\s*,\s*/);
  // Gutenberg headings already put the complete family name before the comma.
  if (second && !/^(?:jr\.?|sr\.?|ii|iii|iv)$/i.test(second)) {
    return first + ", " + second.replace(/\s+\([^()]*\)$/, "");
  }

  const words = first.split(/\s+/);
  if (words.length < 2) return first;
  const surname = words.pop();
  return surname + ", " + words.join(" ");
}

export function compareAuthors(a: string | null, b: string | null, collator: Intl.Collator, direction: 1 | -1 = 1) {
  const left = authorHeading(a);
  const right = authorHeading(b);
  if (!left || !right) return Number(!left) - Number(!right);
  return direction * collator.compare(left, right);
}
