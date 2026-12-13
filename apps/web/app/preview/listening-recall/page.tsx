import { VocabularyScreen } from "../../(protected)/vocabulary/VocabularyScreen";
import type { LibraryGlossaryItem } from "../../(protected)/library/feature/types/glossaryItem";
import { sampleAudioClip } from "../reading-setup/sampleReader";

export const metadata = { title: "Listening recall · Babeling", robots: { index: false } };

const cards = [
  {
    form: "lapin", gloss: "rabbit", pos: "noun",
    target: "Un lapin blanc a traversé le chemin.", source: "A white rabbit crossed the path.", match: "rabbit",
    explanation: "In **un lapin blanc**, the color comes after the noun. **Blanc** agrees with the masculine noun **lapin**.",
    example: { target: "Le lapin a mangé une carotte.", source: "The rabbit ate a carrot." },
  },
  {
    form: "lisait", lemma: "lire", gloss: "was reading", pos: "verb",
    target: "Elle lisait dans le jardin.", source: "She was reading in the garden.", match: "was reading",
    explanation: "**Lisait** is the imperfect of **lire**. It describes an activity that was in progress.",
    example: { target: "Elle lisait les gros titres chaque matin.", source: "She read the headlines every morning." },
  },
  {
    form: "berge", gloss: "riverbank", pos: "noun",
    target: "Sur la berge nous avons vu un héron.", source: "On the riverbank we saw a heron.", match: "riverbank",
    explanation: "**La berge** is the land along the edge of a river or canal.",
    example: { target: "Le bateau a atteint la berge.", source: "The boat reached the bank." },
  },
  {
    form: "chaleur", gloss: "heat", pos: "noun",
    target: "La chaleur la rendait somnolente.", source: "The heat made her sleepy.", match: "heat",
    explanation: "The first **la** goes with **chaleur**. The second means *her* and refers to the person feeling sleepy.",
    example: { target: "Je pouvais sentir la chaleur.", source: "I could feel the heat." },
  },
];

// These hand-authored sentences each contain the marked phrase exactly once.
function sentence(text: string, match: string) {
  const words = text.split(" ");
  const first = words.indexOf(match.split(" ")[0]);
  return {
    words, spaces: words.map((_, i) => i === words.length - 1 ? "" : " "),
    globalWordIds: words.map((_, i) => i),
    highlightedLocalWordIds: match.split(" ").map((_, i) => first + i),
  };
}

export default function ListeningPreview() {
  const clips: Record<string, string> = {};
  const items: LibraryGlossaryItem[] = cards.map(({ form, lemma, gloss, pos, target, source, match, explanation, example }, i) => {
    for (const text of [form, target, example.target]) {
      const clip = sampleAudioClip(text, "fr");
      if (!clip) throw new Error(`Missing listening sample for ${text}`);
      clips[text] = clip.url;
    }
    const pair = { tgt: sentence(target, form), src: sentence(source, match) };
    return {
      glossaryItemId: i + 1, documentTitle: "French listening practice", srcLang: "en", tgtLang: "fr",
      createdAt: new Date(Date.UTC(2026, 11, 10 - i)).toISOString(),
      definition: {
        form, lemma: lemma ?? form, gloss, posForm: pos, posLemma: pos, ipaForm: null, ipaLemma: null,
        tgtSentence: target, srcSentence: source, tgtParagraph: target, srcParagraph: source,
        contextAlignment: { sentence: pair, paragraph: pair },
        documentId: 1, pageId: i + 1, parId: 0, sentId: 0, wordId: pair.tgt.highlightedLocalWordIds[0],
      },
      usage: { explanation, examples: [example] },
    };
  });
  return <VocabularyScreen glossaryItems={items} listeningDemoClips={clips} />;
}
