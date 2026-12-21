import { LoadingStopIcon } from "@/app/components/LoadingStopIcon";
import { Volume2 } from "lucide-react";
import { cn } from "@/lib/utils";

export function PronunciationIcon({ active, className }: { active: boolean; className?: string }) {
  if (active) return <LoadingStopIcon className={className} />;
  return (
    <span aria-hidden="true" className={cn("relative inline-grid size-4 shrink-0 place-items-center", className)}>
      <Volume2 className="size-full" />
    </span>
  );
}
