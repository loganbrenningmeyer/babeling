import { Fragment } from "react";
import type { WordSelection } from "./Passage";
import type { ExcerptToken, PassageToken } from "./excerpt";

function highlightedSentence(tokens: PassageToken[], selected: number[]) {
  return tokens.map(token => <Fragment key={token.id}>
    {selected.includes(token.id) ? <mark>{token.word}</mark> : token.word}{token.space}
  </Fragment>);
}

export function makeReviewWords(excerpt: { fr: ExcerptToken[]; en: PassageToken[] }, saved: WordSelection[] = []) {
  // Demo words use the same recorded audio and explanations as starred words.
  const reviewSelection = !saved.length
    ? excerpt.fr.filter(t => t.entry && ["sentier", "rivière", "pins"].includes(t.word))
      .map(token => ({ language: "fr" as const, token }))
    : saved;
  return reviewSelection.map(({ language, token }) => {
    // Keep starred words in their original context. Vary the practice prompts
    // only for the built-in set, retaining each word's recorded pronunciation.
    const word = { language, form: token.word, gloss: token.entry!.definition.gloss, clip: token.clip };
    if (!saved.length && token.word === "sentier") return {
      ...word,
      prompt: <>Le <mark>sentier</mark> traverse la forêt.</>,
      reference: <>The <mark>trail</mark> crosses the forest.</>,
      explanation: "A **sentier** is a narrow path, usually made for walking.",
    };
    if (!saved.length && token.word === "rivière") return {
      ...word,
      prompt: <>Nous avons traversé la <mark>rivière</mark> sur un vieux pont de bois.</>,
      reference: <>We crossed the <mark>river</mark> on an old wooden bridge.</>,
      explanation: "The phrase **traverser la rivière** means to cross the river.",
    };
    return {
      ...word,
      explanation: token.entry!.usage.explanation,
      prompt: highlightedSentence(excerpt[language], [token.id]),
      reference: highlightedSentence(excerpt.en, token.links),
    };
  });
}
