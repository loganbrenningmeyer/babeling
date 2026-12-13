import type { LibraryGlossaryItem } from "../../library/feature/types/glossaryItem";

export type VocabularyMeaning = LibraryGlossaryItem & { contexts: LibraryGlossaryItem[] };

// Preserve the user's sort order and the original occurrence objects for review.
// An older server or preview without IDs must never merge unrelated words.
export function groupMeanings(items: LibraryGlossaryItem[]): VocabularyMeaning[] {
  const groups = new Map<string | number, VocabularyMeaning>();
  for (const item of items) {
    const key = item.meaningId || item.glossaryItemId;
    const group = groups.get(key);
    if (group) group.contexts.push(item);
    else groups.set(key, { ...item, contexts: [item] });
  }
  return [...groups.values()];
}

export type VocabularyWord = LibraryGlossaryItem & {
  wordKey: string;
  meanings: VocabularyMeaning[];
  contextCount: number;
};

export function wordKey(item: LibraryGlossaryItem) {
  const spelling = (item.definition.lemma?.trim() || item.definition.form.trim())
    .normalize("NFC").replaceAll("’", "'").toLowerCase();
  return JSON.stringify([item.tgtLang, spelling]);
}

// The shelf groups spellings. Review and context navigation still use meaning IDs.
export function groupWords(items: LibraryGlossaryItem[]): VocabularyWord[] {
  const words = new Map<string, VocabularyWord>();
  for (const meaning of groupMeanings(items)) {
    const key = wordKey(meaning);
    let word = words.get(key);
    if (!word) {
      word = { ...meaning, wordKey: key, meanings: [], contextCount: 0 };
      words.set(key, word);
    }
    word.meanings.push(meaning);
    word.contextCount += meaning.contexts.length;
  }
  return [...words.values()];
}
