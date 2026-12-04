import { useId } from "react";
import { ChevronDown, LoaderCircle, Volume2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PopoverAnchor, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { blurScopes, type BlurMode } from "../../types/blur";
import type { ReaderMsgs } from "../ReaderShell";
import { ScopeSlider } from "../Reader/ScopeSlider";
import { playbackSpeeds, setPlaybackSpeed, usePlaybackSpeed } from "@/app/hooks/usePlaybackSpeed";
import styles from "./ListenControl.module.css";

export function ListenControl({ enabled, disabled, loading, msgs, onToggle }: {
  enabled: boolean;
  disabled: boolean;
  loading: boolean;
  msgs: ReaderMsgs["listen"];
  onToggle: () => void;
}) {
  return (
    <PopoverAnchor className={`${styles.control} rounded-full border bg-background text-foreground/70`}>
      <Button
        type="button" variant="ghost" size="icon-sm" disabled={disabled}
        aria-label={msgs.toggle} aria-pressed={enabled} title={msgs.toggle}
        className="rounded-l-full rounded-r-none aria-pressed:bg-foreground aria-pressed:text-background dark:aria-pressed:hover:bg-foreground/95 dark:aria-pressed:hover:text-background"
        onClick={onToggle}
      >
        {loading ? <LoaderCircle className="size-4 motion-safe:animate-spin" /> : <Volume2 className="size-4" />}
      </Button>
      <PopoverTrigger asChild>
        <Button
          type="button" variant="ghost" size="icon-sm" disabled={disabled}
          aria-label={msgs.settings} title={msgs.settings}
          className="w-7 rounded-l-none rounded-r-full border-l data-[state=open]:bg-muted"
        >
          <ChevronDown aria-hidden="true" className="size-3.5" />
        </Button>
      </PopoverTrigger>
    </PopoverAnchor>
  );
}

export function ListenSettings({ scope, msgs, labels, badgeClassName, onScopeChange }: {
  scope: BlurMode;
  msgs: ReaderMsgs["listen"];
  labels: Record<BlurMode, string>;
  badgeClassName: string;
  onScopeChange: (scope: BlurMode) => void;
}) {
  const speed = usePlaybackSpeed();
  const speedGroup = useId();

  return (
    <PopoverContent
      aria-label={msgs.settings} side="bottom" align="start" sideOffset={6} collisionPadding={8}
      className={`${styles.panel} w-max max-w-[calc(100vw-1rem)] rounded-xl px-4 pb-1 pt-3`}
    >
      <div className={styles.scope}>
        <ScopeSlider scopes={blurScopes} value={scope} name={msgs.prefix} prefix={msgs.prefix}
          labels={labels} badgeClassName={badgeClassName} onChange={onScopeChange} />
      </div>
      <fieldset className={styles.speed}>
        <legend>{msgs.speed}</legend>
        <div className={styles.stops}>
          {playbackSpeeds.map(rate => (
            <label key={rate}>
              <input type="radio" name={speedGroup} value={rate} checked={speed === rate}
                onChange={() => setPlaybackSpeed(rate)} />
              <span>{rate}×</span>
            </label>
          ))}
        </div>
      </fieldset>
    </PopoverContent>
  );
}
