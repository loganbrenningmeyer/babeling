"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";
import styles from "./ScopeControl.module.css";

type SplitControlProps = {
  enabled?: boolean;
  disabled?: boolean;
  icon: ReactNode;
  settingsLabel: string;
  mirrorOnMobile?: boolean;
  mirrored?: boolean;
  wide?: boolean;
  showSettings?: boolean;
  children: ReactNode;
} & ({
  decorativeAction: true;
} | {
  decorativeAction?: false;
  toggleLabel: string;
  toggleTitle?: string;
  onToggle: () => void;
});

export function SplitControl(props: SplitControlProps) {
  const { enabled, disabled, icon, settingsLabel, mirrorOnMobile, mirrored, wide, showSettings = true, children } = props;
  const [open, setOpen] = useState(false);
  const control = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  if (open && (disabled || !showSettings)) setOpen(false);

  useEffect(() => {
    if (!open) return;
    const dismissOutside = (event: PointerEvent) => {
      if (event.target instanceof Node && !control.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", dismissOutside, true);
    return () => document.removeEventListener("pointerdown", dismissOutside, true);
  }, [open]);

  return (
    <div className={styles.connected} ref={control} data-extra-settings={wide || undefined} data-mirrored={mirrored || undefined} data-single={!showSettings || undefined} data-open={open || undefined}
      data-mobile-mirrored={mirrorOnMobile || undefined} data-decorative-action={props.decorativeAction || undefined}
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
          {props.decorativeAction
            ? <span aria-hidden="true" className={styles.toggle}>{icon}</span>
            : <button type="button" className={styles.toggle} aria-label={props.toggleLabel} title={props.toggleTitle ?? props.toggleLabel}
                aria-pressed={enabled} disabled={disabled} onClick={props.onToggle}>{icon}</button>}
          {showSettings && <button type="button" ref={trigger} aria-label={settingsLabel} title={settingsLabel}
            aria-expanded={open} aria-controls={panelId} disabled={disabled} onClick={() => setOpen(!open)}>
            <ChevronDown aria-hidden="true" className="size-3.5" />
          </button>}
        </div>
        {showSettings && <div id={panelId} role="group" aria-label={settingsLabel} inert={!open} aria-hidden={!open}
          className={`dropdown-surface ${styles.connectedOptions}`}>
          <div className={`${styles.settingsBody} ${styles.menuText}`}>
            {children}
          </div>
        </div>}
      </div>
    </div>
  );
}
