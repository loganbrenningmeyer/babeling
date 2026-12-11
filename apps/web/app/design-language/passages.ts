import type { TokenBlock } from "@/app/(protected)/documents/feature/types/pageTranslation";
import type { ReaderSession } from "@/app/(protected)/documents/feature/types/readerSession";

// Each row is an aligned English/French token pair and its grammatical class.
// The two short sentences share a paragraph so all three reveal scopes can be compared.
type Pair = [english: string, french: string, part: string];
function passage(sentences: Pair[][]) {
  const pairs = sentences.flat();
  const ids = pairs.map((_, i) => i);
  const sentIds = sentences.flatMap((words, i) => words.map(() => i));
  const sentToWordIds = Object.fromEntries(sentences.map((_, i) => [i, ids.filter(id => sentIds[id] === i)]));
  const sentenceIds = sentences.map((_, i) => i);
  const spaces = ids.map(i => i === ids.length - 1 ? "" : " ");
  function block(side: 0 | 1): TokenBlock {
    return {
      words: pairs.map(pair => pair[side]), spaces, sentIds, parIds: ids.map(() => 0),
      parToSentIds: { 0: sentenceIds }, parToWordIds: { 0: ids }, sentToWordIds,
      sentToParIds: Object.fromEntries(sentenceIds.map(i => [i, 0])),
    };
  }
  const links = Object.fromEntries(ids.map(i => [i, [i]]));
  const src = block(0);
  const tgt = block(1);
  const session: ReaderSession = {
    srcText: src.words.join(" "), tgtText: tgt.words.join(" "),
    alignment: { src, tgt, align: { srcToTgt: links, tgtToSrc: links } },
    ui: { blurredSource: new Set(ids), navSentId: -1, navParId: -1 },
  };
  return { session, pairs };
}
export const passages = [
  passage([[["The", "Le", "article"], ["wind", "vent", "noun"], ["blows.", "souffle.", "verb"]],
    [["The", "Les", "article"], ["leaves", "feuilles", "noun"], ["tremble.", "tremblent.", "verb"]]]),
  passage([[["The", "La", "article"], ["rain", "pluie", "noun"], ["falls.", "tombe.", "verb"]],
    [["The", "La", "article"], ["river", "rivière", "noun"], ["rises.", "monte.", "verb"]]]),
];

// Longer lines let the reader study compare header alignment and inline notes after wrapping.
export const studyPassages = [
  passage([
    [["The", "Le", "article"], ["wind", "vent", "noun"], ["crosses", "traverse", "verb"], ["the", "la", "article"], ["square", "place", "noun"], ["before", "avant", "preposition"], ["the", "la", "article"], ["rain.", "pluie.", "noun"]],
    [["The", "Les", "article"], ["children", "enfants", "noun"], ["watch", "regardent", "verb"], ["the", "les", "article"], ["clouds", "nuages", "noun"], ["behind", "derrière", "preposition"], ["the", "la", "article"], ["station.", "gare.", "noun"]],
    [["A", "Une", "article"], ["woman", "femme", "noun"], ["closes", "ferme", "verb"], ["the", "la", "article"], ["door", "porte", "noun"], ["without", "sans", "preposition"], ["a", "un", "article"], ["word.", "mot.", "noun"]],
  ]),
  passages[1],
];
