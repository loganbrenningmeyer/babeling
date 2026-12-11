import { VocabularyScreen } from "../../(protected)/vocabulary/VocabularyScreen";
import { sampleVocabulary } from "./sampleVocabulary";

export const metadata = { title: "Vocabulary review demo · Babeling", robots: { index: false } };

export default function ReviewPreview() {
  return <VocabularyScreen glossaryItems={sampleVocabulary} />;
}
