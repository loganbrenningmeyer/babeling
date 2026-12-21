"use client";

import { useState, type ReactNode } from "react";
import { Monitor, Moon, Sun } from "lucide-react";

import { LanguageOptionLabel } from "@/app/components/LanguageOptionLabel";
import layout from "@/app/components/ReadingGrid.module.css";
import { useMessages } from "@/app/hooks/useMessages";
import { getUiLangsMap, toUiLang } from "@/app/i18n/messages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import menu from "@/components/ScopeControl/ScopeControl.module.css";
import {
  Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { isReaderFont, readerFontGroups, readerFonts } from "@/lib/reader-font";
import { ARABIC_BETA, TRANSLATION_LANGS } from "@/types/langs";

type Option = { value: string; label: string; display?: ReactNode };
type OptionGroup = { heading: string; options: Option[] };

function PreferenceField({ id, label, description, value, groups, disabled, onChange }: {
  id: string;
  label: string;
  description: string;
  value: string;
  groups: OptionGroup[];
  disabled: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <div className="grid gap-3 py-4 sm:grid-cols-[minmax(0,1fr)_minmax(11rem,auto)] sm:items-center sm:gap-6">
      <div>
        <label id={id + "-label"} htmlFor={id} className="text-sm font-semibold">{label}</label>
        <p id={id + "-description"} className="mt-1 text-[13px] leading-5 text-muted-foreground">{description}</p>
      </div>
      <Select disabled={disabled} onValueChange={onChange} value={value}>
        <SelectTrigger id={id} aria-labelledby={id + "-label " + id + "-value"} aria-describedby={id + "-description"}
          className="w-full cursor-pointer rounded-none border-border-strong bg-background shadow-none hover:[&_:is([data-choice],[data-language-name])]:underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-index-blue focus-visible:ring-0 dark:bg-background dark:hover:bg-background data-[state=open]:[&>svg]:rotate-180">
          <SelectValue id={id + "-value"} />
        </SelectTrigger>
        <SelectContent align="end" position="popper" collisionPadding={12} className="font-sans">
          {groups.map(({ heading, options }) => (
            <SelectGroup key={heading} className="border border-border [&+&]:mt-2">
              <SelectLabel className={`${menu.headingTint} type-ui-label`}>{heading}</SelectLabel>
              {options.map(option => (
                <SelectItem key={option.value} value={option.value} textValue={option.label}
                  className="min-h-9 cursor-pointer rounded-none border-t border-border data-[state=checked]:bg-muted data-[highlighted]:bg-accent data-[state=checked]:[&_:is([data-choice],[data-language-name])]:underline decoration-2 underline-offset-4">
                  <span data-choice="">{option.display ?? option.label}</span>
                </SelectItem>
              ))}
            </SelectGroup>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

function PreferenceSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid border-t border-border-strong pb-5 lg:grid-cols-[minmax(13rem,1fr)_2fr] lg:gap-10 lg:pb-8">
      <h2 className="pt-3 font-serif text-2xl">{title}</h2>
      <div className="min-w-0 divide-y divide-border">{children}</div>
    </section>
  );
}

export default function PreferencesPage() {
  const { readerFont, setReaderFont, loading, srcLang, tgtLang, theme, uiLang,
    setSrcLang, setTgtLang, setTheme, setUiLang } = useUserPreferences();
  const [savingFont, setSavingFont] = useState(false);
  const [fontSaveFailed, setFontSaveFailed] = useState(false);
  const m = useMessages();
  const p = m.preferences;
  const resolvedUiLang = toUiLang(uiLang);
  const arabicLabel = new Intl.DisplayNames([resolvedUiLang], { type: "language" }).of("ar") ?? "العربية";
  const languageOptions = [
    { value: "none", label: p.noPreference },
    ...TRANSLATION_LANGS.map(code => ({
      value: code, label: m.langs[code],
      display: <LanguageOptionLabel catalogStyle code={code} label={m.langs[code]} />,
    })),
    ...(ARABIC_BETA ? [{
      value: "ar", label: arabicLabel,
      display: <span data-language-name="" className="font-mono text-teal-700 dark:text-teal-300">{arabicLabel} · Beta</span>,
    }] : []),
  ];
  const themes = [
    { value: "system", label: p.themeSystem, icon: Monitor },
    { value: "light", label: p.themeLight, icon: Sun },
    { value: "dark", label: p.themeDark, icon: Moon },
  ] as const;

  async function chooseFont(value: string) {
    if (!isReaderFont(value)) return;
    setSavingFont(true);
    setFontSaveFailed(false);
    try {
      await setReaderFont(value);
    } catch {
      setFontSaveFailed(true);
    } finally {
      setSavingFont(false);
    }
  }

  return (
    <div data-preferences="" className={`${layout.pageGutter} min-h-screen pb-12 font-sans`}>
      <div className={layout.pageContent}>
        <header className={layout.masthead}><h1 className="type-page-title">{m.nav.preferences}</h1></header>
        <PreferenceSection title={p.languageDefaultsTitle}>
          <PreferenceField id="preferred-src-lang" label={p.preferredSourceLabel} description={p.preferredSourceDescription}
            value={srcLang === "ar" && !ARABIC_BETA ? "none" : srcLang ?? "none"} disabled={loading} groups={[{ heading: p.preferredSourceLabel, options: languageOptions }]}
            onChange={value => setSrcLang(value === "none" ? null : value)} />
          <PreferenceField id="preferred-tgt-lang" label={m.browse.readingLanguage} description={p.preferredTargetDescription}
            value={tgtLang === "ar" && !ARABIC_BETA ? "none" : tgtLang ?? "none"} disabled={loading} groups={[{ heading: m.browse.readingLanguage, options: languageOptions }]}
            onChange={value => setTgtLang(value === "none" ? null : value)} />
          <PreferenceField id="preferred-ui-lang" label={p.interfaceLanguageLabel} description={p.interfaceLanguageDescription}
            value={resolvedUiLang} disabled={loading} onChange={setUiLang}
            groups={[{ heading: p.interfaceLanguageLabel, options: getUiLangsMap(resolvedUiLang).map(lang => ({ value: lang.code, label: lang.label })) }]} />
        </PreferenceSection>
        <PreferenceSection title={p.appearanceTitle}>
          <div>
            <PreferenceField id="reader-font" label={p.readerFontLabel} description={p.readerFontDescription}
              value={readerFont} disabled={loading || savingFont} onChange={chooseFont}
              groups={readerFontGroups.map(({ family, fonts }) => ({
                heading: p[family],
                options: fonts.map(value => ({
                  value, label: readerFonts[value].label,
                  display: <span className={readerFonts[value].className}>{readerFonts[value].label}</span>,
                })),
              }))} />
            {fontSaveFailed && <p role="alert" className="pb-3 text-sm text-destructive">{p.readerFontError}</p>}
          </div>
          <fieldset className="min-w-0 py-4" aria-labelledby="theme-label" aria-describedby="theme-description">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex-1 basis-52">
                <span id="theme-label" className="text-sm font-semibold">{p.summaryTheme}</span>
                <p id="theme-description" className="mt-1 text-[13px] leading-5 text-muted-foreground">{p.appearanceInfo}</p>
              </div>
              <div className="flex max-w-full flex-wrap border border-border-strong">
                {themes.map(({ value, label, icon: Icon }) => (
                  <label key={value} className="relative inline-flex min-h-9 cursor-pointer items-center gap-1.5 px-2.5 text-sm hover:bg-accent has-checked:bg-muted has-focus-visible:outline-2 has-focus-visible:-outline-offset-2 has-focus-visible:outline-index-blue">
                    <input className="peer absolute inset-0 h-full w-full cursor-pointer opacity-0" type="radio" name="theme" value={value} checked={theme === value}
                      onChange={() => setTheme(value)} />
                    <Icon size={15} aria-hidden="true" />
                    <span className="decoration-2 underline-offset-4 peer-checked:font-semibold peer-checked:underline">{label}</span>
                  </label>
                ))}
              </div>
            </div>
          </fieldset>
        </PreferenceSection>
      </div>
    </div>
  );
}
