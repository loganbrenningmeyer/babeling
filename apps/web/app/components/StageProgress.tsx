import {
  BookOpen, Check, CloudUpload, Download, FileText,
  Languages, Link2, ListTree, Upload,
} from "lucide-react";
import { cn } from "@/lib/utils";
import styles from "./StageProgress.module.css";

const stageIcons = {
  savingText: FileText,
  downloadingBook: Download,
  preparingUpload: Upload,
  uploadingDocument: CloudUpload,
  preparingPages: ListTree,
  openingReader: BookOpen,
  translating: Languages,
  aligning: Link2,
};

export function StageProgress<Step extends keyof typeof stageIcons>({ steps, current, labels, variant, className }: {
  steps: readonly Step[];
  current: Step | "complete";
  labels: Record<Step, string> & { complete?: string };
  variant?: "reader" | "button";
  className?: string;
}) {
  const complete = current === "complete";
  const index = complete ? steps.length : steps.indexOf(current);
  const Icon = complete ? Check : stageIcons[current];
  // Share boundary colors between segments, ending at teal on the theme's blue-to-green ramp.
  const stops = Array.from({ length: steps.length + 1 }, (_, i) =>
    `color-mix(in oklch, var(--primary), var(--success) ${80 * i / steps.length}%)`
  );

  return (
    <span className={cn("flex items-center gap-2.5", variant === "reader" && styles.reader, complete && styles.complete, className)}>
      {complete && <span className="sr-only">{labels.complete}</span>}
      <span aria-hidden="true" className="grid size-8 shrink-0 place-items-center rounded-lg bg-current/10" style={{ color: stops[index] }}>
        <Icon className="size-4" />
      </span>
      <span className={cn("min-w-0 flex-1", styles.details)}>
        <span className={cn("flex flex-col gap-1.5", styles.content)}>
          <span className={cn("flex items-baseline justify-between gap-3 text-sm font-medium leading-tight", complete && "invisible")}>
            {/* Stacking the labels reserves the width of the longest translation. */}
            <span className="grid">
              {steps.map(step => (
                <span key={step} className={cn("col-start-1 row-start-1", step !== current && "invisible")}>
                  {labels[step]}
                </span>
              ))}
            </span>
            <span className="text-[10px] font-semibold tabular-nums text-muted-foreground">
              {complete ? steps.length : index + 1}/{steps.length}
            </span>
          </span>
          <span aria-hidden="true" className="flex gap-[3px]">
            {steps.map((step, i) => (
              <span key={step} className="h-1 flex-1 overflow-hidden rounded-full bg-muted">
                <span
                  className={styles.fill}
                  style={{ backgroundImage: `linear-gradient(90deg in oklch, ${stops[i]}, ${stops[i + 1]})` }}
                  data-state={i < index ? "done" : i === index ? "active" : "pending"}
                />
              </span>
            ))}
          </span>
        </span>
      </span>
    </span>
  );
}
