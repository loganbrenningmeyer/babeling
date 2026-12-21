import { VocabularyScreen } from "../../(protected)/vocabulary/VocabularyScreen";
import { samples } from "./samples";

export default function DictionaryPreview() {
  return <VocabularyScreen glossaryItems={samples} />;
}
