import type { LibraryGlossaryItem } from "../../(protected)/library/feature/types/glossaryItem";

function sampleSentence(words: string[], highlightedLocalWordIds: number[]) {
  return {
    words, highlightedLocalWordIds,
    spaces: words.map((_, index) => index < words.length - 1 ? " " : ""),
    globalWordIds: words.map((_, index) => index),
  };
}

export const sampleVocabulary: LibraryGlossaryItem[] = [
  {
    lemma: "rien", gloss: "nothing", partOfSpeech: "pronoun", documentTitle: "Alice in Wonderland",
    tgt: {
      ...sampleSentence(["Il", "n’", "y", "avait", "là", "rien", "de", "particulièrement", "remarquable."], [5]),
      spaces: [" ", "", " ", " ", " ", " ", " ", " ", ""],
      partnerLocalWordIds: [1],
    },
    src: sampleSentence("There was nothing particularly remarkable about it.".split(" "), [2]),
    usage: {
      explanation: "Here **n’ … rien** means “nothing.” The **ne** shortens to **n’** before **y**.",
      examples: [{ target: "Je n’ai **rien** vu.", source: "I saw **nothing**." }],
    },
  },
  {
    lemma: "vérité",
    gloss: "truth",
    documentTitle: "Pride and Prejudice",
    partOfSpeech: "noun",
    tgt: sampleSentence("Si peu que l’on connaisse les sentiments ou les intentions d’un tel homme lorsqu’il arrive pour la première fois dans un voisinage, cette vérité est si bien ancrée dans l’esprit des familles des environs qu’elles le considèrent comme la propriété légitime de l’une ou l’autre de leurs filles.".split(" "), [23]),
    src: sampleSentence("However little known the feelings or views of such a man may be on his first entering a neighbourhood, this truth is so well fixed in the minds of the surrounding families, that he is considered as the rightful property of some one or other of their daughters.".split(" "), [20]),
    usage: {
      explanation: "Cette vérité refers back to the belief introduced in the opening line of the novel.",
      examples: [{ target: "Elle connaît la vérité.", source: "She knows the truth." }],
    },
  },
  { lemma: "tenir à", usage: { explanation: "Tenir à expresses personal attachment here.", examples: [{ target: "Je tiens à cette lettre.", source: "This letter means a lot to me." }, { target: "Il tient beaucoup à ce carnet.", source: "This notebook means a lot to him." }] }, gloss: "to care about", tgt: sampleSentence(["Elle", "tient", "à", "cette", "photo."], [1, 2]),
    src: sampleSentence(["This", "photo", "means", "a", "lot", "to", "her."], [2, 3, 4, 5]) },
  { lemma: "se rendre compte", usage: { explanation: "The expression describes becoming aware of something.", examples: [{ target: "Elle se rend compte du danger.", source: "She realizes the danger." }, { target: "Je me rends compte de mon erreur.", source: "I realize my mistake." }] }, gloss: "to realize", tgt: sampleSentence(["Il", "se", "rend", "compte", "de", "son", "erreur."], [1, 2, 3]),
    src: sampleSentence(["He", "realizes", "his", "mistake."], [1]) },
  { lemma: "avoir hâte", usage: { explanation: "Avoir hâte de introduces something someone is eager to do.", examples: [{ target: "J’ai hâte de te revoir.", source: "I’m looking forward to seeing you again." }, { target: "Ils ont hâte de commencer.", source: "They’re looking forward to getting started." }] }, gloss: "to look forward to something", tgt: sampleSentence(["Nous", "avons", "hâte", "de", "partir."], [1, 2]),
    src: sampleSentence(["We’re", "looking", "forward", "to", "leaving."], [1, 2, 3]) },
].map(({ lemma, gloss, tgt, src, usage, documentTitle = "French reading notes", partOfSpeech = "verb phrase" }, index) => {
  const tgtSentence = tgt.words.map((word, i) => word + tgt.spaces[i]).join("");
  const srcSentence = src.words.join(" ");
  const sentence = { tgt, src };
  return {
    blankChoices: [
      null, ["question", "promesse", "rumeur"], ["regarde", "encadre", "décrit"],
      ["se moque", "se plaint", "se méfie"], ["avons peur", "avons besoin", "avons prévu"],
    ][index],
    reviewChoices: [
      ["everything", "something", "anything"], ["rumor", "question", "secret"],
      ["to display", "to collect", "to frame"], ["to forget", "to ignore", "to hide"],
      ["to postpone something", "to plan something", "to cancel something"],
    ][index],
    glossaryItemId: index + 1, documentTitle, tgtLang: "fr", srcLang: "en",
    createdAt: new Date(Date.UTC(2026, 11, 9 - index)).toISOString(),
    definition: {
      lemma, gloss, form: tgt.highlightedLocalWordIds.map(i => tgt.words[i]).join(" "),
      posForm: partOfSpeech, posLemma: partOfSpeech, ipaForm: null, ipaLemma: null,
      tgtSentence, srcSentence, tgtParagraph: tgtSentence, srcParagraph: srcSentence,
      contextAlignment: { sentence, paragraph: sentence },
      documentId: 1, pageId: index + 1, parId: 0, sentId: 0, wordId: tgt.highlightedLocalWordIds[0],
    },
    usage,
  };
});
