import type { UiLang } from "./locales";

// Saved cards retain their reference language even when a beta is disabled.
const column: Record<UiLang, number> = { en: 0, es: 1, fr: 2, de: 3, it: 4, ar: 5, pt: 6 };

// Dictionary codes and preview POS tags share the same learner-facing labels.
const labels: Record<string, readonly [string, string, string, string, string, string, string]> = {
  abbrev: ["abbreviation", "abreviatura", "abréviation", "Abkürzung", "abbreviazione", "اختصار", "abreviatura"],
  adj: ["adjective", "adjetivo", "adjectif", "Adjektiv", "aggettivo", "صفة", "adjetivo"],
  adj_noun: ["adjectival noun", "sustantivo adjetival", "nom adjectival", "substantiviertes Adjektiv", "sostantivo aggettivale", "اسم وصفي", "substantivo adjetival"],
  adp: ["preposition", "preposición", "préposition", "Präposition", "preposizione", "حرف جر", "preposição"],
  adv: ["adverb", "adverbio", "adverbe", "Adverb", "avverbio", "ظرف", "advérbio"],
  adv_phrase: ["adverbial phrase", "locución adverbial", "locution adverbiale", "Adverbialphrase", "locuzione avverbiale", "عبارة ظرفية", "locução adverbial"],
  affix: ["affix", "afijo", "affixe", "Affix", "affisso", "زائدة صرفية", "afixo"],
  article: ["article", "artículo", "article", "Artikel", "articolo", "أداة تعريف أو تنكير", "artigo"],
  aux: ["auxiliary", "auxiliar", "auxiliaire", "Hilfsverb", "ausiliare", "فعل مساعد", "verbo auxiliar"],
  character: ["character", "carácter", "caractère", "Schriftzeichen", "carattere", "محرف", "caractere"],
  circumfix: ["circumfix", "circunfijo", "circonfixe", "Zirkumfix", "circonfisso", "زائدة مزدوجة", "circunfixo"],
  classifier: ["classifier", "clasificador", "classificateur", "Klassifikator", "classificatore", "مصنِّف", "classificador"],
  cconj: ["conjunction", "conjunción", "conjonction", "Konjunktion", "congiunzione", "حرف عطف", "conjunção"],
  contraction: ["contraction", "contracción", "contraction", "Kontraktion", "contrazione", "صيغة مختصرة", "contração"],
  det: ["determiner", "determinante", "déterminant", "Artikelwort", "determinante", "محدِّد", "determinante"],
  infix: ["infix", "infijo", "infixe", "Infix", "infisso", "حشو صرفي", "infixo"],
  interfix: ["interfix", "interfijo", "interfixe", "Interfix", "interfisso", "وصلة صرفية", "interfixo"],
  intj: ["interjection", "interjección", "interjection", "Interjektion", "interiezione", "اسم فعل أو تعجب", "interjeição"],
  noun: ["noun", "sustantivo", "nom", "Substantiv", "sostantivo", "اسم", "substantivo"],
  num: ["numeral", "numeral", "numéral", "Zahlwort", "numerale", "عدد", "numeral"],
  onomatopoeia: ["onomatopoeia", "onomatopeya", "onomatopée", "Lautmalerei", "onomatopea", "محاكاة صوتية", "onomatopeia"],
  part: ["particle", "partícula", "particule", "Partikel", "particella", "أداة", "partícula"],
  participle: ["participle", "participio", "participe", "Partizip", "participio", "اسم فاعل أو مفعول", "particípio"],
  phrase: ["phrase", "locución", "locution", "Wendung", "locuzione", "عبارة", "locução"],
  postp: ["postposition", "posposición", "postposition", "Postposition", "posposizione", "حرف جر لاحق", "posposição"],
  prefix: ["prefix", "prefijo", "préfixe", "Präfix", "prefisso", "سابقة", "prefixo"],
  prep_phrase: ["prepositional phrase", "locución preposicional", "locution prépositive", "Präpositionalphrase", "locuzione preposizionale", "شبه جملة جار ومجرور", "locução prepositiva"],
  preverb: ["preverb", "preverbo", "préverbe", "Präverb", "preverbo", "سابقة فعلية", "pré-verbo"],
  pron: ["pronoun", "pronombre", "pronom", "Pronomen", "pronome", "ضمير", "pronome"],
  propn: ["proper noun", "nombre propio", "nom propre", "Eigenname", "nome proprio", "اسم علم", "nome próprio"],
  proverb: ["proverb", "refrán", "proverbe", "Sprichwort", "proverbio", "مَثَل", "provérbio"],
  punct: ["punctuation", "puntuación", "ponctuation", "Satzzeichen", "punteggiatura", "علامة ترقيم", "pontuação"],
  quantifier: ["quantifier", "cuantificador", "quantificateur", "Quantor", "quantificatore", "محدِّد كمية", "quantificador"],
  root: ["root", "raíz", "racine", "Wurzel", "radice", "جذر", "raiz"],
  suffix: ["suffix", "sufijo", "suffixe", "Suffix", "suffisso", "لاحقة", "sufixo"],
  syllable: ["syllable", "sílaba", "syllabe", "Silbe", "sillaba", "مقطع صوتي", "sílaba"],
  symbol: ["symbol", "símbolo", "symbole", "Symbol", "simbolo", "رمز", "símbolo"],
  typographic_variant: ["typographic variant", "variante tipográfica", "variante typographique", "typografische Variante", "variante tipografica", "شكل طباعي بديل", "variante tipográfica"],
  verb: ["verb", "verbo", "verbe", "Verb", "verbo", "فعل", "verbo"],
};

const byTag = new Map(Object.entries(labels).flatMap(([tag, translations]) =>
  [tag, ...translations.map(label => label.toLowerCase())].map(key => [key, translations] as const)
));
const aliases: Record<string, string> = { prep: "adp", conj: "cconj", sconj: "cconj", particle: "part", name: "propn", sym: "symbol" };

export function partOfSpeechLabel(value: string, reference: UiLang) {
  const tag = value.trim().toLowerCase();
  return byTag.get(aliases[tag] ?? tag)?.[column[reference]] ?? "";
}
