"use client";

import { useMessages } from "@/app/hooks/useMessages";
import { Moon, Sun } from "lucide-react";

import { useUserPreferences } from "@/components/UserPreferencesProvider";

export function useThemeToggle() {
  const { isDark, setTheme } = useUserPreferences();
  const m = useMessages();
  const nextTheme = isDark ? "light" : "dark";
  return { isDark, label: isDark ? m.nav.lightMode : m.nav.darkMode, toggle: () => setTheme(nextTheme) };
}

export function ThemeToggle() {
  const { isDark, label, toggle } = useThemeToggle();

  const Icon = isDark ? Sun : Moon;

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      title={label}
      className="inline-flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-none border border-border-strong bg-background text-foreground hover:border-index-blue hover:text-index-blue focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-index-blue"
    >
      <Icon aria-hidden="true" className="size-4" />
    </button>
  );
}
