import { enabledLanguages } from "../../../../types/languageOrder";
import type { LibraryGlossaryItem } from "../../library/feature/types/glossaryItem";
import type { GlossaryContextTokenSlice } from "../../documents/feature/types/glossaryItem";

export type ReviewMode = "listeningRecall" | "multipleChoice" | "contextualRecall" | "fillBlank" | "reverseRecall";

export function canMask({ words, highlightedLocalWordIds: ids }: GlossaryContextTokenSlice) {
  return ids.length > 0 && ids.every(i => Number.isInteger(i) && words[i]?.trim());
}

export function blankAnswer(item: LibraryGlossaryItem) {
  const slice = item.definition.contextAlignment.sentence.tgt;
  const ids = [...slice.highlightedLocalWordIds].sort((a, b) => a - b);
  if (!canMask(slice) || ids.some((id, i) => id !== ids[0] + i)) return "";
  return ids.map((id, i) => slice.words[id] + (i < ids.length - 1 ? slice.spaces[id] ?? " " : "")).join("").trim();
}

export function hasChoices(key: string, alternatives?: string[] | null) {
  return !!key && Array.isArray(alternatives) && alternatives.length === 3 &&
    alternatives.every(a => typeof a === "string" && a.trim()) &&
    new Set([key, ...alternatives].map(a => a.normalize("NFKC").replace(/[ـً-ْٰ]/gu, "").trim().toLowerCase())).size === 4;
}

export function shuffledAnswers(item: LibraryGlossaryItem, blank = false) {
  const answers = blank ? [blankAnswer(item), ...(item.blankChoices ?? [])]
    : [item.definition.gloss.trim(), ...(item.reviewChoices ?? [])];
  for (let i = answers.length - 1; i > 0; --i) {
    const j = Math.floor(Math.random() * (i + 1));
    [answers[i], answers[j]] = [answers[j], answers[i]];
  }
  return answers;
}

const spokenLanguages = new Set<string>(enabledLanguages("listeningRecall"));

export function canListen(item: LibraryGlossaryItem) {
  const form = item.definition.form.trim();
  // Arabic also needs a verified reading at display time.
  return !!form && spokenLanguages.has(item.tgtLang) &&
    (item.tgtLang !== "ar" || !/\s/u.test(form));
}

// Draw without replacement so even short sessions include a mix of prompts.
export function createReviewQueue(items: LibraryGlossaryItem[]) {
  const bags = new Map<string, ReviewMode[]>();
  return items.map(item => {
    const d = item.definition;
    if (!d.gloss.trim()) return { item, mode: "contextualRecall" as const };
    const eligible = canMask(d.contextAlignment.sentence.tgt);
    const choice = eligible && hasChoices(d.gloss.trim(), item.reviewChoices);
    const blank = hasChoices(blankAnswer(item), item.blankChoices);
    const listening = canListen(item);
    const key = `${choice}-${blank}-${listening}`;
    const bag = bags.get(key) ?? [];
    bags.set(key, bag);
    if (!bag.length) {
      bag.push("contextualRecall", "reverseRecall");
      if (listening) bag.push("listeningRecall");
      if (choice) bag.push("multipleChoice");
      if (blank) bag.push("fillBlank");
    }
    const [mode] = bag.splice(Math.floor(Math.random() * bag.length), 1);
    return { item, mode, answers: mode === "multipleChoice" || mode === "fillBlank"
      ? shuffledAnswers(item, mode === "fillBlank") : undefined };
  });
}
