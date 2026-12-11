"use client";

import {
  SignedIn,
  SignedOut,
  SignInButton,
  UserButton,
} from "@clerk/nextjs";
import { useId } from "react";
import { BookOpen, ChevronDown, Moon, SlidersHorizontal, Sun } from "lucide-react";

import { useThemeToggle } from "@/components/ThemeToggle";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useMessages } from "@/app/hooks/useMessages";
import { TRANSLATION_LANGS } from "@/types/langs";
import { getLangColors } from "@/lib/langs";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import styles from "@/components/ScopeControl/ScopeControl.module.css";
import languageStyles from "./UserMenu.module.css";

import { LanguageOptionLabel } from "@/app/components/LanguageOptionLabel";

export function UserMenu() {
  const { isDark, label, toggle } = useThemeToggle();
  const { srcLang, tgtLang, setSrcLang, setTgtLang, loading } = useUserPreferences();
  const m = useMessages();
  const groupId = useId();
  const reading = TRANSLATION_LANGS.find(code => code === tgtLang);
  const reference = TRANSLATION_LANGS.find(code => code === srcLang);
  const languageGroups = [
    { id: "reading", label: m.browse.readingLanguage, selected: reading, other: reference, select: setTgtLang },
    { id: "reference", label: m.browse.reference, selected: reference, other: reading, select: setSrcLang },
  ];
  const languageSummary = languageGroups.map(group =>
    `${group.label}, ${group.selected ? m.langs[group.selected] : m.preferences.noPreference}`,
  ).join(" / ");
  const ThemeIcon = isDark ? Sun : Moon;

  return (
    <div className="flex min-w-0 items-center gap-3">
      <SignedOut>
        <SignInButton mode="modal">
          <button type="button"
            className="inline-flex h-10 cursor-pointer items-center justify-center whitespace-nowrap rounded-none bg-foreground px-4 font-mono text-sm font-medium text-background hover:bg-index-blue focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-index-blue">
            {m.nav.signIn}
          </button>
        </SignInButton>
      </SignedOut>

      <SignedIn>
        <Popover>
          <PopoverTrigger asChild>
            <button type="button" disabled={loading} aria-label={languageSummary}
              className={`${languageStyles.trigger} group inline-flex min-h-9 min-w-0 max-w-[calc(100vw-4.5rem)] cursor-pointer items-center gap-2 border border-border bg-background px-2 py-1 text-left font-mono text-xs disabled:opacity-50`}>
              <span className={`inline-flex min-w-0 items-center gap-1.5 ${reading ? getLangColors(reading)?.text ?? "" : ""}`}>
                <BookOpen aria-hidden="true" className="size-3.5 shrink-0" />
                <span data-language-name="" className="truncate">{reading ? m.langs[reading] : m.browse.readingLanguage}</span>
              </span>
              <span aria-hidden="true" className="h-3 border-l border-border-strong" />
              <span data-language-name="" className={`truncate ${reference ? getLangColors(reference)?.text ?? "" : "text-muted-foreground"}`}>
                {reference ? m.langs[reference] : m.browse.reference}
              </span>
              <ChevronDown aria-hidden="true" className="size-3.5 shrink-0 group-data-[state=open]:rotate-180" />
            </button>
          </PopoverTrigger>
          <PopoverContent align="end" collisionPadding={12} aria-label={m.preferences.languageDefaultsTitle}
            className={`${languageStyles.groups} dropdown-surface grid max-h-[var(--radix-popover-content-available-height)] w-80 max-w-[calc(100vw-1.5rem)] grid-cols-2 gap-2 overflow-y-auto rounded-none p-1.5 text-sm`}>
            {languageGroups.map(group => (
              <fieldset key={group.id} className={`${styles.choices} ${languageStyles.options} min-w-0`}>
                <legend className="font-mono"><span className={styles.headingTint}>{group.label}</span></legend>
                <label className={styles.scopeRow}>
                  <input type="radio" name={`${groupId}-${group.id}`} value="" checked={!group.selected}
                    onChange={() => group.select(null)} />
                  <span data-language-name="" className="font-mono">{m.nav.anyLanguage}</span>
                </label>
                {TRANSLATION_LANGS.map(code => (
                  <label key={code} className={styles.scopeRow}>
                    <input type="radio" name={`${groupId}-${group.id}`} value={code} checked={code === group.selected}
                      disabled={code === group.other} onChange={() => group.select(code)} />
                    <LanguageOptionLabel catalogStyle code={code} label={m.langs[code]} />
                  </label>
                ))}
              </fieldset>
            ))}
          </PopoverContent>
        </Popover>
        <UserButton>
          {/* Keep Babeling's preferences alongside the Clerk account controls. */}
          <UserButton.MenuItems>
            <UserButton.Link
              href="/preferences"
              label={m.nav.preferences}
              labelIcon={<SlidersHorizontal className="size-4" />}
            />
            <UserButton.Action
              label={label}
              labelIcon={<ThemeIcon className="size-4" />}
              onClick={toggle}
            />
          </UserButton.MenuItems>
        </UserButton>
      </SignedIn>
    </div>
  );
}
