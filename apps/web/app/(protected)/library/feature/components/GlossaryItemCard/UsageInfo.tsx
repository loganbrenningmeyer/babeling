import { useSyncExternalStore } from "react";
import { ExampleTranslations } from "@/app/components/ExampleTranslations";
import ReactMarkdown from "react-markdown";

import type { LibraryGlossaryItem } from "../../types/glossaryItem";


const tapExamplesQuery = "(width < 48rem), (hover: none), (pointer: coarse)";

function subscribeToInputChanges(onChange: () => void) {
  const query = window.matchMedia(tapExamplesQuery);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

const prefersTap = () => window.matchMedia(tapExamplesQuery).matches;

// Render bilingual examples in the saved source / study order.
export function UsageInfo({
  explanation,
  examples,
}: {
  explanation: LibraryGlossaryItem["usage"]["explanation"],
  examples: LibraryGlossaryItem["usage"]["examples"],
}) {
  const tapToTranslate = useSyncExternalStore(subscribeToInputChanges, prefersTap, () => false);

  return (
    <div
      className="
        prose prose-md max-w-none font-sans
        text-foreground
        prose-headings:text-foreground
        prose-p:text-foreground
        prose-li:text-foreground
        prose-strong:text-foreground
        prose-em:text-foreground/90
        prose-code:text-foreground
        [&_li::marker]:text-muted-foreground
      "
    >
      {/* -------------------------
      //* Explanation
      //* ------------------------- */}
      <ReactMarkdown>{explanation}</ReactMarkdown>

      {/* -------------------------
      //* Examples
      //* ------------------------- */}
      <ExampleTranslations examples={examples} tapToTranslate={tapToTranslate} />
    </div>
  )
}
