"use client";

import { useId, type ReactNode } from "react";
import { SplitControl } from "./SplitControl";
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
  return (
    <SplitControl enabled={enabled} disabled={disabled} icon={icon} toggleLabel={toggleLabel}
      toggleTitle={toggleTitle} settingsLabel={settingsLabel} onToggle={onToggle}
      mirrorOnMobile={mirrorOnMobile} wide={Boolean(children)}>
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
    </SplitControl>
  );
}
