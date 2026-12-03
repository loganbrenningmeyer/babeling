import { useRef } from "react";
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
  const iconRef = useRef<HTMLSpanElement>(null);
  const Icon = value ? Eye : EyeOff;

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
        transition-colors duration-300 ease-in-out motion-reduce:transition-none
      `}
      onClick={() => {
        onChange(!value);
        if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
          iconRef.current?.animate(
            [{ transform: "scale(0.8)" }, { transform: "scale(1.1)" }, { transform: "scale(1)" }],
            { duration: 200, easing: "ease-out" },
          );
        }
      }}
      aria-pressed={value}
    >
      <span ref={iconRef} className="inline-flex">
        <Icon aria-hidden="true" className="size-3.5" />
      </span>
    </Button>
  );
}
