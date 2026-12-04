import { useId, useState } from "react";
import { useMessages } from "@/app/hooks/useMessages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { isReaderFont, readerFontGroups, readerFonts } from "@/lib/reader-font";
import styles from "@/components/ScopeControl/ScopeControl.module.css";
import { pageStyles, type ReaderPageStyle, type ReaderPageStylePreference } from "../../hooks/useReaderPageStyle";
import layout from "./ReaderLayout.module.css";


export const defaultTypeSize = 20;
export const minTypeSize = 15;
export const maxTypeSize = 28;

export function ReaderTypeSettings({ size, onSizeChange, pageStyle, pageStylePreference, onPageStyleChange, inert }: {
  pageStyle: ReaderPageStyle;
  pageStylePreference: ReaderPageStylePreference;
  onPageStyleChange: (style: ReaderPageStylePreference) => void;
  size: number;
  onSizeChange: (next: number) => void;
  inert: boolean;
}) {
  const p = useMessages().preferences;
  const { readerFont, setReaderFont, loading } = useUserPreferences();
  const group = useId();
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  async function chooseFont(value: string) {
    if (!isReaderFont(value)) return;
    setSaving(true);
    setFailed(false);
    try {
      await setReaderFont(value);
    } catch {
      setFailed(true);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" inert={inert} aria-label={p.readingSettings} title={p.readingSettings}
          className={`${layout.underlineControl} relative grid size-8 shrink-0 cursor-pointer place-items-center font-reading text-lg italic text-index-blue`}>
          Aa
        </button>
      </PopoverTrigger>
      <PopoverContent data-page-style={pageStyle} align="end" sideOffset={4} collisionPadding={8} aria-label={p.readingSettings}
        className="dropdown-surface w-[17.5rem] max-h-[var(--radix-popover-content-available-height)] overflow-y-auto max-w-[calc(100vw-1rem)] p-3 font-ui text-sm">
        <label className="block">
          <span className="flex items-baseline justify-between font-folio text-[11px] font-semibold text-muted-foreground">
            <span className={styles.headingTint}>{p.readerSizeLabel}</span>
            <span aria-hidden="true">{size} px</span>
          </span>
          <input type="range" min={minTypeSize} max={maxTypeSize} value={size} aria-label={p.readerSizeLabel}
            aria-valuetext={`${size} px`} onChange={e => onSizeChange(e.currentTarget.valueAsNumber)}
            className="mt-1 h-7 w-full cursor-pointer accent-index-blue" />
        </label>
        <div className={styles.settingsSection}>
          <fieldset className={styles.choices} disabled={loading || saving}>
            <legend className={`font-folio ${styles.familyLegend}`}><span className={styles.headingTint}>{p.fontLabel}</span></legend>
            <div className={layout.typeFamilies}>
              {readerFontGroups.map(({ family, fonts }) => (
                <div key={family} className={layout.typeFamily}>
                  <div id={`${group}-${family}`} className="mx-1.5 mb-1 font-ui text-[11px] font-semibold uppercase leading-4 tracking-[0.025em] text-foreground/80">{p[family]}</div>
                  <div role="group" aria-labelledby={`${group}-${family}`}>
                    {fonts.map(value => (
                      <label key={value} className={styles.scopeRow}>
                        <input type="radio" name={group} value={value} checked={readerFont === value}
                          onChange={() => chooseFont(value)} />
                        <span className={readerFonts[value].className}>{readerFonts[value].label}</span>
                      </label>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </fieldset>
        </div>
        <div className={styles.settingsSection}>
          <fieldset className={styles.choices}>
            <legend className="font-folio"><span className={styles.headingTint}>{p.pageStyleLabel}</span></legend>
            <div className={layout.pageStyleChoices}>
              {(["followApp", ...pageStyles] as const).map(style => {
                const automatic = style === "followApp";
                const selected = pageStylePreference === style;
                const label = automatic ? p.readerThemeAuto : p.pageStyles[style];

                return (
                  <label key={style} className="min-w-0 flex-col gap-1 py-1 text-center"
                    title={automatic ? p.followAppTheme : undefined}>
                    <input type="radio" name={`${group}-page`} value={style} checked={selected}
                      onChange={() => onPageStyleChange(style)} aria-label={label}
                      aria-description={automatic ? p.followAppTheme : undefined} />
                    <span aria-hidden="true" data-page-style={automatic ? undefined : style}
                      className={`grid h-9 w-full place-items-center rounded-sm border border-border font-reading text-lg ${automatic ? layout.autoPageSwatch : "bg-background text-foreground"}`}>
                      <span>Aa</span>
                    </span>
                    <span className={`text-xs ${selected ? "font-semibold underline decoration-index-blue decoration-2 underline-offset-4" : ""}`}>
                      {label}
                    </span>
                  </label>
                );
              })}
            </div>
          </fieldset>
        </div>
        {failed && <p role="alert" className="mt-2 text-xs text-destructive">{p.readerFontError}</p>}
      </PopoverContent>
    </Popover>
  );
}
