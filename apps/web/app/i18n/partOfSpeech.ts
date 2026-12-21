import type { UiLang } from "./locales";

// Saved cards retain their reference language even when a beta is disabled.
const column: Record<UiLang, number> = { en: 0, es: 1, fr: 2, de: 3, it: 4, ar: 5 };

// Dictionary codes and preview POS tags share the same learner-facing labels.
const labels: Record<string, readonly [string, string, string, string, string, string]> = {
  abbrev: ["abbreviation", "abreviatura", "abréviation", "Abkürzung", "abbreviazione", "اختصار"],
  adj: ["adjective", "adjetivo", "adjectif", "Adjektiv", "aggettivo", "صفة"],
  adj_noun: ["adjectival noun", "sustantivo adjetival", "nom adjectival", "substantiviertes Adjektiv", "sostantivo aggettivale", "اسم وصفي"],
  adp: ["preposition", "preposición", "préposition", "Präposition", "preposizione", "حرف جر"],
  adv: ["adverb", "adverbio", "adverbe", "Adverb", "avverbio", "ظرف"],
  adv_phrase: ["adverbial phrase", "locución adverbial", "locution adverbiale", "Adverbialphrase", "locuzione avverbiale", "عبارة ظرفية"],
  affix: ["affix", "afijo", "affixe", "Affix", "affisso", "زائدة صرفية"],
  article: ["article", "artículo", "article", "Artikel", "articolo", "أداة تعريف أو تنكير"],
  aux: ["auxiliary", "auxiliar", "auxiliaire", "Hilfsverb", "ausiliare", "فعل مساعد"],
  character: ["character", "carácter", "caractère", "Schriftzeichen", "carattere", "محرف"],
  circumfix: ["circumfix", "circunfijo", "circonfixe", "Zirkumfix", "circonfisso", "زائدة مزدوجة"],
  classifier: ["classifier", "clasificador", "classificateur", "Klassifikator", "classificatore", "مصنِّف"],
  cconj: ["conjunction", "conjunción", "conjonction", "Konjunktion", "congiunzione", "حرف عطف"],
  contraction: ["contraction", "contracción", "contraction", "Kontraktion", "contrazione", "صيغة مختصرة"],
  det: ["determiner", "determinante", "déterminant", "Artikelwort", "determinante", "محدِّد"],
  infix: ["infix", "infijo", "infixe", "Infix", "infisso", "حشو صرفي"],
  interfix: ["interfix", "interfijo", "interfixe", "Interfix", "interfisso", "وصلة صرفية"],
  intj: ["interjection", "interjección", "interjection", "Interjektion", "interiezione", "اسم فعل أو تعجب"],
  noun: ["noun", "sustantivo", "nom", "Substantiv", "sostantivo", "اسم"],
  num: ["numeral", "numeral", "numéral", "Zahlwort", "numerale", "عدد"],
  onomatopoeia: ["onomatopoeia", "onomatopeya", "onomatopée", "Lautmalerei", "onomatopea", "محاكاة صوتية"],
  part: ["particle", "partícula", "particule", "Partikel", "particella", "أداة"],
  participle: ["participle", "participio", "participe", "Partizip", "participio", "اسم فاعل أو مفعول"],
  phrase: ["phrase", "locución", "locution", "Wendung", "locuzione", "عبارة"],
  postp: ["postposition", "posposición", "postposition", "Postposition", "posposizione", "حرف جر لاحق"],
  prefix: ["prefix", "prefijo", "préfixe", "Präfix", "prefisso", "سابقة"],
  prep_phrase: ["prepositional phrase", "locución preposicional", "locution prépositive", "Präpositionalphrase", "locuzione preposizionale", "شبه جملة جار ومجرور"],
  preverb: ["preverb", "preverbo", "préverbe", "Präverb", "preverbo", "سابقة فعلية"],
  pron: ["pronoun", "pronombre", "pronom", "Pronomen", "pronome", "ضمير"],
  propn: ["proper noun", "nombre propio", "nom propre", "Eigenname", "nome proprio", "اسم علم"],
  proverb: ["proverb", "refrán", "proverbe", "Sprichwort", "proverbio", "مَثَل"],
  punct: ["punctuation", "puntuación", "ponctuation", "Satzzeichen", "punteggiatura", "علامة ترقيم"],
  quantifier: ["quantifier", "cuantificador", "quantificateur", "Quantor", "quantificatore", "محدِّد كمية"],
  root: ["root", "raíz", "racine", "Wurzel", "radice", "جذر"],
  suffix: ["suffix", "sufijo", "suffixe", "Suffix", "suffisso", "لاحقة"],
  syllable: ["syllable", "sílaba", "syllabe", "Silbe", "sillaba", "مقطع صوتي"],
  symbol: ["symbol", "símbolo", "symbole", "Symbol", "simbolo", "رمز"],
  typographic_variant: ["typographic variant", "variante tipográfica", "variante typographique", "typografische Variante", "variante tipografica", "شكل طباعي بديل"],
  verb: ["verb", "verbo", "verbe", "Verb", "verbo", "فعل"],
};

const byTag = new Map(Object.entries(labels).flatMap(([tag, translations]) =>
  [tag, ...translations.map(label => label.toLowerCase())].map(key => [key, translations] as const)
));
const aliases: Record<string, string> = { prep: "adp", conj: "cconj", sconj: "cconj", particle: "part", name: "propn", sym: "symbol" };

export function partOfSpeechLabel(value: string, reference: UiLang) {
  const tag = value.trim().toLowerCase();
  return byTag.get(aliases[tag] ?? tag)?.[column[reference]] ?? "";
}
