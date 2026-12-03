import { cn } from "@/lib/utils";
import styles from "./ScopeSlider.module.css";

export function ScopeSlider<T extends string>({ scopes, value, onChange, labels, name, prefix, badgeClassName, onSelect }: {
  scopes: readonly T[];
  value: T;
  onChange: (value: T) => void;
  labels: Record<T, string>;
  name: string;
  prefix?: string;
  badgeClassName?: string;
  onSelect?: () => void;
}) {
  return (
    <label className={`inline-flex shrink-0 flex-col items-center text-xs leading-none ${styles.labeled}`}>
      <span className="flex items-center justify-center gap-1.5 whitespace-nowrap">
        {prefix && <span>{prefix}</span>}
        <span className={cn(
          "grid place-items-center text-center",
          "rounded-md border px-2 py-1 font-bold saturate-[0.65]",
          value === "none" ? "border-border bg-muted text-muted-foreground" : badgeClassName,
        )}>
          {scopes.map(scope => (
            <span key={scope} aria-hidden={scope !== value} className="col-start-1 row-start-1"
              style={{ visibility: scope === value ? undefined : "hidden" }}>
              {labels[scope]}
            </span>
          ))}
        </span>
      </span>
      <span className={styles.track}>
        <span aria-hidden className={styles.notches}>{scopes.map(scope => <i key={scope} className={scope === "none" ? styles.noneNotch : undefined} />)}</span>
        <input
          type="range" min={0} max={scopes.length - 1} step={1}
          value={scopes.indexOf(value)}
          aria-label={name}
          aria-valuetext={labels[value]}
          onPointerDown={onSelect}
          onChange={event => onChange(scopes[event.currentTarget.valueAsNumber])}
        />
      </span>
    </label>
  );
}
