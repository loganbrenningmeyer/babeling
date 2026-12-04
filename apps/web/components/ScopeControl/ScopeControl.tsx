"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";
import styles from "./ScopeControl.module.css";

export function ScopeControl<T extends string>({ enabled, disabled, icon, toggleLabel, toggleTitle = toggleLabel, settingsLabel, heading,
  scopes, scope, labels, onToggle, onScopeChange, mirrorOnMobile, children }: {
  enabled: boolean;
  disabled?: boolean;
  icon: ReactNode;
  toggleLabel: string;
  toggleTitle?: string;
  settingsLabel: string;
  heading: { click: string; tap: string };
  scopes: readonly T[];
  scope: T;
  labels: Record<T, string>;
  onToggle: () => void;
  onScopeChange: (scope: T) => void;
  mirrorOnMobile?: boolean;
  children?: ReactNode;
}) {
  const scopeGroup = useId();
  const [open, setOpen] = useState(false);
  const control = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (disabled) setOpen(false);
    if (!open || disabled) return;
    const dismissOutside = (event: PointerEvent) => {
      if (event.target instanceof Node && !control.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", dismissOutside, true);
    return () => document.removeEventListener("pointerdown", dismissOutside, true);
  }, [open, disabled]);

  return (
    <div className={styles.connected} ref={control} data-extra-settings={children ? true : undefined} data-open={open || undefined}
      data-mobile-mirrored={mirrorOnMobile || undefined}
      onBlur={event => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={event => {
        if (open && event.key === "Escape") {
          event.preventDefault();
          event.stopPropagation();
          setOpen(false);
          trigger.current?.focus();
        }
      }}>
      <div className={styles.surface}>
        <div className={styles.actions}>
          <button type="button" className={styles.toggle} aria-label={toggleLabel} title={toggleTitle}
            aria-pressed={enabled} disabled={disabled} onClick={onToggle}>{icon}</button>
          <button type="button" ref={trigger} aria-label={settingsLabel} title={settingsLabel}
            aria-expanded={open} aria-controls={panelId} disabled={disabled} onClick={() => setOpen(!open)}>
            <ChevronDown aria-hidden="true" className="size-3.5" />
          </button>
        </div>
        <div id={panelId} role="group" aria-label={settingsLabel} inert={!open} aria-hidden={!open}
          className={`dropdown-surface ${styles.connectedOptions}`}>
          <div className={styles.settingsBody}>
            <fieldset className={styles.choices}>
              <legend className="font-folio">
                <span className={`${styles.headingTint} ${styles.clickHeading}`}>{heading.click}</span>
                <span className={`${styles.headingTint} ${styles.tapHeading}`}>{heading.tap}</span>
              </legend>
              {scopes.map(option => (
                <label key={option} className={styles.scopeRow}>
                  <input type="radio" name={scopeGroup} value={option} checked={scope === option}
                    onChange={() => onScopeChange(option)} />
                  <span>{labels[option]}</span>
                </label>
              ))}
            </fieldset>
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}
