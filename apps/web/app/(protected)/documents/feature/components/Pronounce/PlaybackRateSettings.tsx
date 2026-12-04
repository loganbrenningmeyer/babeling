import { useId } from "react";
import { playbackSpeeds, setPlaybackSpeed, usePlaybackSpeed } from "@/app/hooks/usePlaybackSpeed";
import styles from "@/components/ScopeControl/ScopeControl.module.css";

export function PlaybackRateSettings({ label }: { label: string }) {
  const speed = usePlaybackSpeed();
  const speedGroup = useId();
  return (
    <div className={styles.settingsSection}>
      <fieldset className={styles.choices}>
        <legend className="font-folio"><span className={styles.headingTint}>{label}</span></legend>
        <div className={styles.rates}>
          {playbackSpeeds.map(rate => (
            <label key={rate}>
              <input type="radio" name={speedGroup} value={rate} checked={speed === rate}
                onChange={() => setPlaybackSpeed(rate)} />
              <span>{rate}×</span>
            </label>
          ))}
        </div>
      </fieldset>
    </div>
  );
}
