import { useEffect, useId, useRef, useState } from "react";
import { LoaderCircle, Volume2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { blurScopes, type BlurMode } from "../../types/blur";
import type { ReaderMsgs } from "../ReaderShell";
import { ScopeSlider } from "../Reader/ScopeSlider";
import { playbackSpeeds, setPlaybackSpeed, usePlaybackSpeed } from "@/app/hooks/usePlaybackSpeed";
import styles from "./ListenControl.module.css";

const hoverCloseDelayMs = 450;

export function ListenControl({ enabled, disabled, loading, scope, msgs, labels, badgeClassName, onToggle, onScopeChange }: {
  enabled: boolean;
  disabled: boolean;
  loading: boolean;
  scope: BlurMode;
  msgs: ReaderMsgs["listen"];
  labels: Record<BlurMode, string>;
  badgeClassName: string;
  onToggle: () => void;
  onScopeChange: (scope: BlurMode) => void;
}) {
  const [picker, setPicker] = useState<"hover" | "open" | null>(null);
  const hoverCloseTimer = useRef<number | undefined>(undefined);
  const controlRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const pickerId = useId();
  const speed = usePlaybackSpeed();
  const open = picker !== null && !disabled;

  useEffect(() => {
    if (!open) return;
    function dismissOutside(event: PointerEvent) {
      if (event.target instanceof Node && !controlRef.current?.contains(event.target)) {
        setPicker(null);
      }
    }
    function onEscape(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      if (controlRef.current?.contains(document.activeElement)) triggerRef.current?.focus();
      setPicker(null);
    }
    document.addEventListener("pointerdown", dismissOutside, true);
    document.addEventListener("keydown", onEscape);
    return () => {
      window.clearTimeout(hoverCloseTimer.current);
      document.removeEventListener("pointerdown", dismissOutside, true);
      document.removeEventListener("keydown", onEscape);
    };
  }, [open]);

  return (
    <div
      ref={controlRef}
      className={styles.control}
      onPointerEnter={event => {
        if (disabled || event.pointerType !== "mouse") return;
        window.clearTimeout(hoverCloseTimer.current);
        setPicker(current => current ?? "hover");
      }}
      onPointerLeave={event => {
        if (event.pointerType !== "mouse" || picker !== "hover") return;
        window.clearTimeout(hoverCloseTimer.current);
        hoverCloseTimer.current = window.setTimeout(() => {
          setPicker(current => current === "hover" ? null : current);
        }, hoverCloseDelayMs);
      }}
      onFocus={event => {
        if (event.target.matches(":focus-visible")) setPicker("open");
      }}
      onBlur={event => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setPicker(null);
      }}
    >
      <Button
        type="button" variant="ghost" size="icon-sm" disabled={disabled}
        ref={triggerRef} aria-expanded={open} aria-controls={open ? pickerId : undefined}
        aria-label={msgs.toggle} aria-pressed={enabled} title={msgs.toggle}
        className="relative z-10 rounded-full border bg-background text-foreground/60 hover:bg-muted aria-pressed:bg-foreground aria-pressed:text-background"
        onClick={event => {
          event.currentTarget.focus();
          if (enabled && !open) {
            setPicker("open");
            return;
          }
          setPicker(enabled ? null : "open");
          onToggle();
        }}
      >
        {loading ? <LoaderCircle className="size-4 motion-safe:animate-spin" /> : <Volume2 className="size-4" />}
      </Button>
      <div id={pickerId} className={styles.flyout} data-open={open} inert={!open} onPointerDown={() => setPicker("open")}>
        <div className={styles.panel}>
          <div className={styles.scope}>
            <ScopeSlider scopes={blurScopes} value={scope} name={msgs.toggle} prefix={msgs.prefix} labels={labels} badgeClassName={badgeClassName}
              onSelect={() => { if (!enabled) onScopeChange(scope); }}
              onChange={onScopeChange} />
          </div>
          <fieldset className={styles.speed}>
            <legend>{msgs.speed}</legend>
            <div className={styles.stops}>
              {playbackSpeeds.map(rate => (
                <label key={rate}>
                  <input type="radio" name={pickerId} value={rate} checked={speed === rate}
                    onChange={() => setPlaybackSpeed(rate)} />
                  <span>{rate}×</span>
                </label>
              ))}
            </div>
          </fieldset>
        </div>
      </div>
    </div>
  );
}
