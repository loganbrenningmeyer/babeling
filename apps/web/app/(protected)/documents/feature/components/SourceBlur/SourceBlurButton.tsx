import { Button } from "@/components/ui/button";
import { Eye, EyeOff } from "lucide-react";


export function SourceBlurButton({
  value,
  onChange,
  showLabel,
  hideLabel,
}: {
  value: boolean,
  onChange: (v: boolean) => void;
  showLabel: string;
  hideLabel: string;
}) {
  // Label the action the click will take based on the current blur state.
  const label = value ? showLabel : hideLabel;

  return (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      title={label}
      aria-label={label}
      className={`
        absolute right-2 top-1/2 size-[26px] -translate-y-1/2 rounded-full sm:right-4
        border border-border/200
        text-foreground/60
        hover:bg-muted
        transition-colors
      `}
      onClick={() => onChange(!value)}
      aria-pressed={value}
    >
      {value ? (
        <Eye className="h-3.5 w-3.5" />
      ) : (
        <EyeOff className="h-3.5 w-3.5" />
      )}
    </Button>
  );
}
