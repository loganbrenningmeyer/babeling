import type { ReactNode } from "react";
import { ExampleText } from "@/app/components/ExampleTranslations";
import { getLangColors } from "@/lib/langs";
import type { LibraryGlossaryItem } from "../../../library/feature/types/glossaryItem";

export function VocabularyExamples({ item, renderReading }: {
  item: LibraryGlossaryItem;
  renderReading?: (text: string, index: number) => ReactNode;
}) {
  const readingRule = getLangColors(item.tgtLang)?.border ?? "border-border-strong";
  const referenceRule = getLangColors(item.srcLang)?.border ?? "border-border-strong";

  return (
    <ul className="grid grid-cols-[fit-content(min(100%,36rem))_minmax(0,1fr)] gap-y-3">
      {item.usage.examples.map((example, index) => (
        <li key={index} className="col-span-full grid min-w-0 grid-cols-subgrid break-words">
          {index > 0 && <hr aria-hidden="true" className="col-span-full mx-4 mb-3 border-border" />}
          <div dir="auto" lang={item.tgtLang} className={`col-span-full min-w-0 border-s-2 ps-3 font-serif text-lg leading-relaxed ${readingRule}`}>
            {renderReading ? renderReading(example.target, index) : <p><ExampleText text={example.target} /></p>}
          </div>
          <p dir="auto" lang={item.srcLang} className={`col-start-1 mt-2 ms-6 min-w-0 border-e-2 pe-2 text-end font-serif text-base leading-relaxed ${referenceRule}`}>
            <ExampleText text={example.source} />
          </p>
        </li>
      ))}
    </ul>
  );
}
