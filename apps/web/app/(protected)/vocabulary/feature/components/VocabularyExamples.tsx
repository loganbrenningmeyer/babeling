import type { ReactNode } from "react";
import { ExampleText } from "@/app/components/ExampleTranslations";
import { getLangColors } from "@/lib/langs";
import type { LibraryGlossaryItem } from "../../../library/feature/types/glossaryItem";

export function VocabularyExamples({ item, renderReading }: {
  item: LibraryGlossaryItem;
  renderReading?: (text: string, index: number) => ReactNode;
}) {
  const rtl = item.tgtLang === "ar";
  const rule = getLangColors(item.tgtLang)?.border ?? "border-border-strong";

  return (
    <ul className="space-y-3">
      {item.usage.examples.map((example, index) => (
        <li key={index} dir={rtl ? "rtl" : "ltr"} className={`min-w-0 break-words border-s-2 ps-3 ${rtl ? "text-right" : "text-left"} ${rule}`}>
          <div dir="auto" lang={item.tgtLang} className="font-serif text-lg leading-relaxed">
            {renderReading ? renderReading(example.target, index) : <p><ExampleText text={example.target} /></p>}
          </div>
          <p dir="auto" lang={item.srcLang} className="mt-1.5 text-base leading-relaxed text-muted-foreground">
            <ExampleText text={example.source} />
          </p>
        </li>
      ))}
    </ul>
  );
}
