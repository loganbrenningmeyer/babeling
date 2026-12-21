import { Square } from "lucide-react";
import { cn } from "@/lib/utils";

export function LoadingStopIcon({ className }: { className?: string }) {
  return (
    <span aria-hidden="true" className={cn("relative inline-grid size-4 shrink-0 place-items-center", className)}>
      <span className="pointer-events-none absolute -inset-0.5 rounded-full border border-current border-r-transparent motion-safe:animate-[spin_1.5s_linear_infinite]" />
      <Square className="size-3/4 fill-current" />
    </span>
  );
}
