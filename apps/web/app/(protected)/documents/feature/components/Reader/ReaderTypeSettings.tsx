import { useId, useState } from "react";
import { useMessages } from "@/app/hooks/useMessages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { isReaderFont, readerFontGroups, readerFonts } from "@/lib/reader-font";
import styles from "@/components/ScopeControl/ScopeControl.module.css";
import { pageStyles, type ReaderPageStyle, type ReaderPageStylePreference } from "../../hooks/useReaderPageStyle";
import layout from "./ReaderLayout.module.css";
import slider from "./ScopeSlider.module.css";


export const defaultTypeSize = 20;
export const minTypeSize = 15;
export const maxTypeSize = 28;

export const defaultPageWidth = 0;
export const minPageWidth = -2;
export const maxPageWidth = 2;

function ReadingSlider({ label, valueLabel, value, min, max, defaultValue, onChange }: {
  label: string;
  valueLabel: string;
  value: number;
  min: number;
  max: number;
  defaultValue: number;
  onChange: (next: number) => void;
}) {
  return (
    <label className={`block ${styles.settingsGroup}`}>
      <span className={`${styles.headingTint} flex items-baseline justify-between font-folio text-[11px] font-semibold text-muted-foreground`}>
        <span>{label}</span>
        <span aria-hidden="true">{valueLabel}</span>
      </span>
      <span className={`${slider.track} ${slider.settingsTrack}`}>
        <span aria-hidden="true" className={slider.notches}>
          {Array.from({ length: max - min + 1 }, (_, index) => (
            <i key={index} data-default={min + index === defaultValue || undefined} />
          ))}
        </span>
        <input type="range" min={min} max={max} step={1} value={value} aria-label={label}
          aria-valuetext={valueLabel} onChange={event => onChange(event.currentTarget.valueAsNumber)} />
      </span>
    </label>
  );
}

export function ReaderTypeSettings({ size, onSizeChange, pageWidth, pageStyle, pageStylePreference, onPageStyleChange, inert }: {
  pageStyle?: ReaderPageStyle;
  pageStylePreference: ReaderPageStylePreference;
  onPageStyleChange: (style: ReaderPageStylePreference) => void;
  size: number;
  onSizeChange: (next: number) => void;
  pageWidth?: { value: number; onChange: (next: number) => void };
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
        className="dropdown-surface w-[17.5rem] max-h-[var(--radix-popover-content-available-height)] overflow-y-auto max-w-[calc(100vw-1rem)] p-1.5 font-ui text-sm">
        <ReadingSlider label={p.readerSizeLabel} valueLabel={`${size} px`} value={size}
          min={minTypeSize} max={maxTypeSize} defaultValue={defaultTypeSize} onChange={onSizeChange} />
        <fieldset className={styles.choices} disabled={loading || saving}>
          <legend className="font-folio"><span className={styles.headingTint}>{p.fontLabel}</span></legend>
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
        {pageWidth && (
          <ReadingSlider label={p.readerWidthLabel} valueLabel={p.readerWidths[pageWidth.value - minPageWidth]} value={pageWidth.value}
            min={minPageWidth} max={maxPageWidth} defaultValue={defaultPageWidth} onChange={pageWidth.onChange} />
        )}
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
                  <span className={`text-xs ${selected ? "font-semibold underline decoration-current decoration-2 underline-offset-4" : ""}`}>
                    {label}
                  </span>
                </label>
              );
            })}
          </div>
        </fieldset>
        {failed && <p role="alert" className="mt-2 text-xs text-destructive">{p.readerFontError}</p>}
      </PopoverContent>
    </Popover>
  );
}
