import { Check } from "lucide-react";
import style from "./ReadingFilterToggle.module.css";

export function ReadingFilterToggle({ label, pressed, disabled, onClick }: {
  label: string;
  pressed: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button type="button" aria-pressed={pressed} disabled={disabled}
      className={style.button} onClick={onClick}>
      <span aria-hidden="true" className={style.indicator}>
        {pressed && <Check size={12} strokeWidth={2.5} />}
      </span>
      <span>{label}</span>
    </button>
  );
}
