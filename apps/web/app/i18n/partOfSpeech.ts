import { UI_LANGS, type UiLang } from "./locales";

// Dictionary codes and preview POS tags share the same learner-facing labels.
const labels: Record<string, readonly [string, string, string, string, string]> = {
  abbrev: ["abbreviation", "abreviatura", "abréviation", "Abkürzung", "abbreviazione"],
  adj: ["adjective", "adjetivo", "adjectif", "Adjektiv", "aggettivo"],
  adj_noun: ["adjectival noun", "sustantivo adjetival", "nom adjectival", "substantiviertes Adjektiv", "sostantivo aggettivale"],
  adp: ["preposition", "preposición", "préposition", "Präposition", "preposizione"],
  adv: ["adverb", "adverbio", "adverbe", "Adverb", "avverbio"],
  adv_phrase: ["adverbial phrase", "locución adverbial", "locution adverbiale", "Adverbialphrase", "locuzione avverbiale"],
  affix: ["affix", "afijo", "affixe", "Affix", "affisso"],
  article: ["article", "artículo", "article", "Artikel", "articolo"],
  aux: ["auxiliary", "auxiliar", "auxiliaire", "Hilfsverb", "ausiliare"],
  character: ["character", "carácter", "caractère", "Schriftzeichen", "carattere"],
  circumfix: ["circumfix", "circunfijo", "circonfixe", "Zirkumfix", "circonfisso"],
  classifier: ["classifier", "clasificador", "classificateur", "Klassifikator", "classificatore"],
  cconj: ["conjunction", "conjunción", "conjonction", "Konjunktion", "congiunzione"],
  contraction: ["contraction", "contracción", "contraction", "Kontraktion", "contrazione"],
  det: ["determiner", "determinante", "déterminant", "Artikelwort", "determinante"],
  infix: ["infix", "infijo", "infixe", "Infix", "infisso"],
  interfix: ["interfix", "interfijo", "interfixe", "Interfix", "interfisso"],
  intj: ["interjection", "interjección", "interjection", "Interjektion", "interiezione"],
  noun: ["noun", "sustantivo", "nom", "Substantiv", "sostantivo"],
  num: ["numeral", "numeral", "numéral", "Zahlwort", "numerale"],
  onomatopoeia: ["onomatopoeia", "onomatopeya", "onomatopée", "Lautmalerei", "onomatopea"],
  part: ["particle", "partícula", "particule", "Partikel", "particella"],
  participle: ["participle", "participio", "participe", "Partizip", "participio"],
  phrase: ["phrase", "locución", "locution", "Wendung", "locuzione"],
  postp: ["postposition", "posposición", "postposition", "Postposition", "posposizione"],
  prefix: ["prefix", "prefijo", "préfixe", "Präfix", "prefisso"],
  prep_phrase: ["prepositional phrase", "locución preposicional", "locution prépositive", "Präpositionalphrase", "locuzione preposizionale"],
  preverb: ["preverb", "preverbo", "préverbe", "Präverb", "preverbo"],
  pron: ["pronoun", "pronombre", "pronom", "Pronomen", "pronome"],
  propn: ["proper noun", "nombre propio", "nom propre", "Eigenname", "nome proprio"],
  proverb: ["proverb", "refrán", "proverbe", "Sprichwort", "proverbio"],
  punct: ["punctuation", "puntuación", "ponctuation", "Satzzeichen", "punteggiatura"],
  quantifier: ["quantifier", "cuantificador", "quantificateur", "Quantor", "quantificatore"],
  root: ["root", "raíz", "racine", "Wurzel", "radice"],
  suffix: ["suffix", "sufijo", "suffixe", "Suffix", "suffisso"],
  syllable: ["syllable", "sílaba", "syllabe", "Silbe", "sillaba"],
  symbol: ["symbol", "símbolo", "symbole", "Symbol", "simbolo"],
  typographic_variant: ["typographic variant", "variante tipográfica", "variante typographique", "typografische Variante", "variante tipografica"],
  verb: ["verb", "verbo", "verbe", "Verb", "verbo"],
};

const byTag = new Map(Object.entries(labels).flatMap(([tag, translations]) =>
  [tag, ...translations.map(label => label.toLowerCase())].map(key => [key, translations] as const)
));
const aliases: Record<string, string> = { prep: "adp", conj: "cconj", sconj: "cconj", particle: "part", name: "propn", sym: "symbol" };

export function partOfSpeechLabel(value: string, reference: UiLang) {
  const tag = value.trim().toLowerCase();
  return byTag.get(aliases[tag] ?? tag)?.[UI_LANGS.indexOf(reference)] ?? "";
}
