import { getLangColors } from "@/lib/langs";
import { cn } from "@/lib/utils";

type Props = {
  label: string;
  languages: readonly string[];
  selected: readonly string[];
  abbreviated?: boolean;
  disabledLanguages?: readonly string[];
  name: (code: string) => string;
  onToggle?: (code: string) => void;
  className: string;
};

export function LanguageOptions({ label, languages, selected, name, abbreviated, disabledLanguages, onToggle, className }: Props) {
  return (
    <div role="group" aria-label={label} className={cn("divide-x divide-foreground/30 border border-foreground/50", className)}>
      {languages.map(code => {
        const colors = getLangColors(code);
        const pressed = selected.includes(code);
        const optionClass = cn(
          "min-h-9 min-w-0 px-1 font-mono text-[13px] font-normal leading-snug decoration-current decoration-2 underline-offset-4 sm:text-sm",
          colors?.text, pressed ? [colors?.bg ?? "bg-muted", "underline"] : onToggle && "hover:bg-muted",
        );
        if (!onToggle) {
          return (
            <span key={code} title={name(code)} className={cn(optionClass, "inline-flex items-center")}>
              {abbreviated ? <><span aria-hidden="true">{code.toUpperCase()}</span><span className="sr-only">{name(code)}</span></> : name(code)}
            </span>
          );
        }
        return (
          <button key={code} type="button" aria-label={abbreviated ? name(code) : undefined} title={abbreviated ? name(code) : undefined}
            disabled={disabledLanguages?.includes(code)} aria-pressed={pressed} onClick={() => onToggle(code)}
            className={cn(
              optionClass,
              "cursor-pointer disabled:cursor-not-allowed disabled:line-through disabled:opacity-50 disabled:hover:bg-transparent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-index-blue",
            )}>
            {abbreviated ? code.toUpperCase() : name(code)}
            {abbreviated && code === "ar" && <span aria-hidden="true" className="ms-1 text-[10px]">Beta</span>}
          </button>
        );
      })}
    </div>
  );
}
