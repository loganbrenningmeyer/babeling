"use client";

import { timedFetch } from "@/lib/timedFetch";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowRight, BookOpen, Monitor, PanelRight, type LucideIcon } from "lucide-react";

import readingInput from "@/app/(protected)/browse/ReadingInput.module.css";
import { LanguageOptionLabel } from "@/app/components/LanguageOptionLabel";
import readingGrid from "@/app/components/ReadingGrid.module.css";
import { Direction } from "radix-ui";
import { uiDirection, isUiLang, UI_LANGS, type UiLang } from "@/app/i18n/locales";
import { messages } from "@/app/i18n/messages";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { TEXT_LANGS, type TextLang } from "@/types/langs";

import { setupCopy } from "./copy";
import { SampleReaderPreview } from "./SampleReaderPreview";
import styles from "./ReadingSetupPreview.module.css";

function LanguageField({ id, label, icon: Icon, hint, placeholder, value, onChange, children }: {
  id: string;
  label: string;
  icon: LucideIcon;
  hint: string;
  placeholder?: string;
  value: string;
  onChange: (value: string) => void;
  children: ReactNode;
}) {
  return (
    <div className={styles.field}>
      <div className={styles.fieldCopy}>
        <Icon size={18} aria-hidden="true" />
        <label id={`${id}-label`} htmlFor={id}>{label}</label>
        <p id={`${id}-hint`}>{hint}</p>
      </div>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger id={id} aria-labelledby={`${id}-label`} aria-describedby={`${id}-hint`}
          className="w-full cursor-pointer rounded-none border-border-strong bg-background px-3 text-[15px] shadow-none focus-visible:outline-2 focus-visible:outline-index-blue focus-visible:ring-0 dark:bg-background dark:hover:bg-accent data-[size=default]:h-auto data-[size=default]:min-h-12">
          <SelectValue placeholder={placeholder} />
        </SelectTrigger>
        <SelectContent position="popper" align="end" collisionPadding={12} className="font-sans">
          {children}
        </SelectContent>
      </Select>
    </div>
  );
}

export function ReadingSetupPreview({ onboarding = false, initialInput, bookId }: { onboarding?: boolean; initialInput?: "find" | "paste"; bookId?: string }) {
  const { browserLang, uiLang } = useUserPreferences();
  const browserLocale = isUiLang(browserLang) ? browserLang : "en";
  const [reading, setReading] = useState<TextLang | "">("");
  const [chosenReference, setChosenReference] = useState<TextLang | "">("");
  const [locale, setInterfaceLanguage] = useState<UiLang>(isUiLang(uiLang) ? uiLang : browserLocale);
  const [outcome, setOutcome] = useState<"continued" | "skipped" | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const reference = chosenReference || (reading === browserLocale ? "" : browserLocale);
  const copy = setupCopy[locale];
  const { langs, browse, preferences } = messages[locale];
  const previewReference = outcome === "skipped" ? browserLocale : reference;
  const exampleReading = previewReference === "fr" ? "es" : "fr";
  const previewReading = outcome === "skipped" ? exampleReading : reading || exampleReading;

  useEffect(() => {
    if (outcome) heading.current?.focus();
  }, [outcome]);

  function chooseReading(value: string) {
    const code = TEXT_LANGS.find(lang => lang === value);
    if (!code) return;
    setReading(code);
    if (value === chosenReference) setChosenReference("");
  }

  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(false);

  async function finish(next: "continued" | "skipped") {
    if (!onboarding) {
      setOutcome(next);
      return;
    }
    if (saving) return;
    setSaving(true);
    setSaveError(false);
    try {
      if (next === "continued") {
        const response = await timedFetch("/api/user_preferences", {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            preferred_src_lang: reference,
            preferred_tgt_lang: reading,
            preferred_ui_lang: locale,
          }),
        });
        if (!response.ok) throw new Error("Could not save reading preferences");
      }
      // Reload the preference provider so Browse starts with the saved filters and locale.
      const destination = initialInput ? `/browse?input=${initialInput}` : bookId ? `/browse?book=${encodeURIComponent(bookId)}` : "/browse";
      window.location.replace(destination);
    } catch {
      setSaveError(true);
      setSaving(false);
    }
  }

  function returnToSetup() {
    setOutcome(null);
    heading.current?.focus();
  }

  return (
    <Direction.Provider dir={uiDirection(locale)}>
    <section dir={uiDirection(locale)} className={`${readingGrid.pageGutter} pb-8 font-sans`} lang={locale} aria-labelledby="reading-setup-heading">
      <div className={`${readingGrid.pageContent} ${styles.layout}`}>
        <div className={styles.setupPanel}>
          <header className={readingGrid.masthead}>
            <div>
              <h1 id="reading-setup-heading" ref={heading} tabIndex={-1} className={`${styles.heading} type-page-title`}>
                {outcome === "continued" ? copy.done : outcome === "skipped" ? copy.skipped : copy.title}
              </h1>
              <p className="mt-2 text-sm text-muted-foreground">{outcome === "continued" ? copy.demo : outcome === "skipped" ? copy.demoSkipped : copy.intro}</p>
            </div>
          </header>
          {outcome ? (
            <div>
              {outcome === "continued" && reading && reference && (
                <dl className={styles.summary}>
                  <div><dt>{browse.readingLanguage}</dt><dd><LanguageOptionLabel code={reading} label={langs[reading]} catalogStyle /></dd></div>
                  <div><dt>{copy.reference}</dt><dd><LanguageOptionLabel code={reference} label={langs[reference]} catalogStyle /></dd></div>
                  <div><dt>{preferences.interfaceLanguageLabel}</dt><dd><LanguageOptionLabel code={locale} label={langs[locale]} catalogStyle /></dd></div>
                </dl>
              )}
              <button type="button" className={readingInput.cancelAction} onClick={returnToSetup}>{copy.back}</button>
            </div>
          ) : (
            <form onSubmit={event => {
              event.preventDefault();
              if (reading && reference) void finish("continued");
            }}>
              <fieldset disabled={saving} className={styles.fields}>
                <LanguageField id="setup-reading" label={browse.readingLanguage} icon={BookOpen} hint={copy.readingHint}
                  placeholder={copy.choose} value={reading} onChange={chooseReading}>
                  {TEXT_LANGS.map(code => (
                    <SelectItem key={code} value={code} className={styles.option}>
                      <LanguageOptionLabel code={code} label={langs[code]} catalogStyle />
                    </SelectItem>
                  ))}
                </LanguageField>
                <LanguageField id="setup-reference" label={copy.reference} icon={PanelRight} hint={copy.referenceHint}
                  placeholder={copy.choose} value={reference} onChange={value => {
                    const code = TEXT_LANGS.find(lang => lang === value);
                    if (code) setChosenReference(code);
                  }}>
                  {TEXT_LANGS.map(code => (
                    <SelectItem key={code} value={code} disabled={code === reading} className={styles.option}>
                      <LanguageOptionLabel code={code} label={langs[code]} catalogStyle />
                    </SelectItem>
                  ))}
                </LanguageField>
                <LanguageField id="setup-interface" label={preferences.interfaceLanguageLabel} icon={Monitor}
                  hint={copy.interfaceHint} value={locale} onChange={value => {
                    if (isUiLang(value)) setInterfaceLanguage(value);
                  }}>
                  {UI_LANGS.map(code => (
                    <SelectItem key={code} value={code} className={styles.option}>
                      <span lang={code}><LanguageOptionLabel code={code} label={messages[code].langs[code]} catalogStyle /></span>
                    </SelectItem>
                  ))}
                </LanguageField>
              </fieldset>
              <div className={styles.actions}>
                <button type="submit" className={`${readingInput.selectAction} ${styles.primaryButton}`} disabled={!reading || !reference || saving}>
                  {copy.continue}<ArrowRight className="rtl:scale-x-[-1]" aria-hidden="true" size={16} />
                </button>
                <button type="button" className={`${readingInput.cancelAction} ${styles.secondaryButton}`} disabled={saving} onClick={() => void finish("skipped")}>{copy.skip}</button>
              </div>
              {saveError && <p role="alert" className="mt-2 text-sm">{copy.saveError}</p>}
              <p className={styles.note}>{copy.preferences}</p>
            </form>
          )}
        </div>
        <SampleReaderPreview reading={previewReading} reference={previewReference} locale={locale} />
      </div>
    </section>
    </Direction.Provider>
  );
}
