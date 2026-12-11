import { useAuth } from "@clerk/nextjs";
import { useId } from "react";
import { playbackSpeeds, setPlaybackSpeed, usePlaybackSpeed, type PlaybackSpeed } from "@/app/hooks/usePlaybackSpeed";
import styles from "@/components/ScopeControl/ScopeControl.module.css";

export function PlaybackRateSettings({ label, local }: {
  label: string;
  local?: { speed: PlaybackSpeed; setSpeed: (speed: PlaybackSpeed) => void };
}) {
  const { isSignedIn } = useAuth();
  const savedSpeed = usePlaybackSpeed();
  const { speed, setSpeed } = local ?? { speed: savedSpeed, setSpeed: (value: PlaybackSpeed) => setPlaybackSpeed(value, !!isSignedIn) };
  const speedGroup = useId();
  return (
    <fieldset className={styles.choices}>
      <legend className="font-mono"><span className={styles.headingTint}>{label}</span></legend>
      <div className={styles.rates}>
        {playbackSpeeds.map(rate => (
          <label key={rate}>
            <input type="radio" name={speedGroup} value={rate} checked={speed === rate}
              onChange={() => setSpeed(rate)} />
            <span>{rate}×</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
