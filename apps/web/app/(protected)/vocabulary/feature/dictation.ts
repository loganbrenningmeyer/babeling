// Compare spelling without penalizing keyboard typography or capitalization.
// Keep accents significant and preserve the original graphemes for feedback.
function letters(text: string) {
  const clean = text.normalize("NFC").trim().replace(/\s+/gu, " ");
  if (!Intl.Segmenter) return Array.from(clean);
  return Array.from(new Intl.Segmenter().segment(clean), part => part.segment);
}

export function spellingDifference(attempt: string, original: string) {
  const typed = letters(attempt);
  const target = letters(original);
  const fold = (letter: string) => letter.toLowerCase().replace(/[’‘]/gu, "'");
  const a = typed.map(fold);
  const b = target.map(fold);
  if (a.length === b.length && a.every((letter, i) => letter === b[i])) return null;

  // Align the two spellings so extra or omitted letters don't shift later matches.
  const swapped = (i: number, j: number) => i >= 2 && j >= 2 &&
    a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1] && a[i - 1] !== a[i - 2];
  const cost = Array.from({ length: a.length + 1 }, () => new Uint32Array(b.length + 1));
  for (let i = 0; i <= a.length; i++) cost[i][0] = i;
  for (let j = 0; j <= b.length; j++) cost[0][j] = j;
  for (let i = 1; i <= a.length; i++) {
    for (let j = 1; j <= b.length; j++) {
      cost[i][j] = a[i - 1] === b[j - 1] ? cost[i - 1][j - 1]
        : 1 + Math.min(cost[i - 1][j], cost[i][j - 1], cost[i - 1][j - 1]);
      if (swapped(i, j)) cost[i][j] = Math.min(cost[i][j], cost[i - 2][j - 2] + 1);
    }
  }

  const wrong = new Set<number>();
  let i = a.length;
  let j = b.length;
  while (i > 0) {
    if (swapped(i, j) && cost[i][j] === cost[i - 2][j - 2] + 1) {
      wrong.add(i - 1).add(i - 2);
      i -= 2;
      j -= 2;
    } else if (cost[i][j] === cost[i - 1][j] + 1) {
      wrong.add(--i);
    } else if (j > 0 && cost[i][j] === cost[i][j - 1] + 1) {
      // An omission has no typed letter to mark.
      j--;
    } else {
      i--;
      j--;
      if (a[i] !== b[j]) wrong.add(i);
    }
  }
  return { typed, wrong };
}
