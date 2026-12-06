"use client";

import {
  SignedIn,
  SignedOut,
  SignInButton,
  UserButton,
} from "@clerk/nextjs";
import { useId } from "react";
import { ChevronDown, Moon, SlidersHorizontal, Sun } from "lucide-react";

import { useThemeToggle } from "@/components/ThemeToggle";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useMessages } from "@/app/hooks/useMessages";
import { TRANSLATION_LANGS } from "@/types/langs";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import styles from "@/components/ScopeControl/ScopeControl.module.css";
import languageStyles from "./UserMenu.module.css";
import { Button } from "@/components/ui/button";

import { LanguageOptionLabel } from "@/app/components/LanguageOptionLabel";

export function UserMenu() {
  const { isDark, label, toggle } = useThemeToggle();
  const { tgtLang, setTgtLang, loading } = useUserPreferences();
  const m = useMessages();
  const groupId = useId();
  const selected = TRANSLATION_LANGS.find(code => code === tgtLang);
  const heading = m.browse.readingLanguage;
  const ThemeIcon = isDark ? Sun : Moon;

  return (
    <div className="flex items-center gap-3">
      <SignedOut>
        <SignInButton mode="modal">
          <Button size="sm" className="h-9 px-4">
            Sign In
          </Button>
        </SignInButton>
      </SignedOut>

      <SignedIn>
        <Popover>
          <PopoverTrigger asChild>
            <button type="button" disabled={loading}
              aria-label={selected ? `${heading}, ${m.langs[selected]}` : m.nav.chooseLanguage}
              className={`${languageStyles.trigger} inline-flex min-h-9 cursor-pointer items-center gap-2 border border-border bg-background px-2 font-ui text-sm disabled:opacity-50 data-[state=open]:[&>svg]:rotate-180`}>
              {selected ? <LanguageOptionLabel catalogStyle code={selected} label={m.langs[selected]} /> : <span data-language-name="">{m.nav.chooseLanguage}</span>}
              <ChevronDown aria-hidden="true" className="size-3.5" />
            </button>
          </PopoverTrigger>
          <PopoverContent align="end" aria-label={heading} className="dropdown-surface w-44 rounded-none p-1.5 text-sm">
            <fieldset className={`${styles.choices} ${languageStyles.options}`}>
              <legend className="font-folio"><span className={styles.headingTint}>{heading}</span></legend>
              {TRANSLATION_LANGS.map(code => (
                <label key={code} className={styles.scopeRow}>
                  <input type="radio" name={groupId} value={code} checked={code === selected}
                    onChange={() => setTgtLang(code)} />
                  <LanguageOptionLabel catalogStyle code={code} label={m.langs[code]} />
                </label>
              ))}
            </fieldset>
          </PopoverContent>
        </Popover>
        <UserButton>
          {/* Keep Babeling's preferences alongside the Clerk account controls. */}
          <UserButton.MenuItems>
            <UserButton.Link
              href="/preferences"
              label="Preferences"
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
