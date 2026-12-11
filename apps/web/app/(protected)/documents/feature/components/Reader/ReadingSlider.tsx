import styles from "@/components/ScopeControl/ScopeControl.module.css";
import slider from "./ScopeSlider.module.css";

export function ReadingSlider({
  label, valueLabel, value, min, max, step = 1, defaultValue, disabled = false, onChange,
}: {
  label: string;
  valueLabel: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  defaultValue: number;
  disabled?: boolean;
  onChange: (next: number) => void;
}) {
  return (
    <label className={`block ${styles.settingsGroup}`}>
      <span className={`${styles.headingTint} flex items-baseline justify-between type-ui-label text-muted-foreground`}>
        <span>{label}</span>
        <span aria-hidden="true">{valueLabel}</span>
      </span>
      <span className={`${slider.track} ${slider.settingsTrack}`}>
        <span aria-hidden="true" className={slider.notches}>
          {Array.from({ length: (max - min) / step + 1 }, (_, index) => (
            <i key={index} data-default={min + index * step === defaultValue || undefined} />
          ))}
        </span>
        <input type="range" min={min} max={max} step={step} value={value} disabled={disabled} aria-label={label}
          aria-valuetext={valueLabel} onChange={event => onChange(event.currentTarget.valueAsNumber)} />
      </span>
    </label>
  );
}
