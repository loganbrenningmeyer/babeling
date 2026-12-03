import { cn } from "@/lib/utils";
import type { ReaderPane } from "./ParagraphGrid";
import layout from "./ReaderLayout.module.css";

// One row per bilingual paragraph so the placeholders follow the real mobile reading order.
const paragraphs = [
  { study: [87, 96, 61], help: [82, 94, 48] },
  { study: [78, 54], help: [86, 69] },
  { study: [85, 97, 89, 42], help: [81, 95, 64] },
  { study: [82, 66], help: [76, 45] },
  { study: [84, 96, 58], help: [80, 93, 52] },
];

function ParagraphPlaceholder({ widths, blurred }: { widths: number[]; blurred?: boolean }) {
  return (
    <div className={cn("space-y-3 py-1 motion-safe:animate-pulse", blurred && "blur-sm")}>
      {widths.map((width, index) => (
        <div key={index} style={{ width: `${width}%` }}
          className="h-3.5 rounded bg-muted-foreground/20 first:ms-[6%]" />
      ))}
    </div>
  );
}

export function TextSkeleton({ studyBorder, helpBorder, blurHelp, expandedPane }: {
  studyBorder: string;
  helpBorder: string;
  blurHelp: boolean;
  expandedPane: ReaderPane | null;
}) {
  return (
    <div aria-hidden="true" className="h-full space-y-8 overflow-y-auto overscroll-y-contain py-8 no-scrollbar">
      {paragraphs.map(({ study, help }, index) => (
        <div className={layout.row} key={index}>
          <div className={cn(layout.cell, studyBorder)} inert={expandedPane === "help"}>
            <ParagraphPlaceholder widths={study} />
          </div>
          <div className={cn(layout.cell, helpBorder)} inert={expandedPane === "study"}>
            <ParagraphPlaceholder widths={help} blurred={blurHelp} />
          </div>
        </div>
      ))}
    </div>
  );
}
