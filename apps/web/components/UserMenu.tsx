"use client";

import {
  SignedIn,
  SignedOut,
  SignInButton,
  UserButton,
} from "@clerk/nextjs";
import { Moon, SlidersHorizontal, Sun } from "lucide-react";

import { useThemeToggle } from "@/components/ThemeToggle";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useMessages } from "@/app/hooks/useMessages";
import { TRANSLATION_LANGS } from "@/types/langs";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Button } from "@/components/ui/button";

export function UserMenu() {
  const { isDark, label, toggle } = useThemeToggle();
  const { tgtLang, setTgtLang, loading } = useUserPreferences();
  const m = useMessages();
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
        <Select
          disabled={loading}
          value={tgtLang ?? "none"}
          onValueChange={(value) => setTgtLang(value === "none" ? null : value)}
        >
          <SelectTrigger aria-label={m.preferences.preferredTargetLabel} size="sm" className="gap-1.5">
            <span className="hidden text-muted-foreground sm:inline">{m.nav.learning}</span>
            <SelectValue />
          </SelectTrigger>
          <SelectContent align="end">
            <SelectItem value="none">{m.preferences.noPreference}</SelectItem>
            {TRANSLATION_LANGS.map(code => (
              <SelectItem key={code} value={code}>{m.langs[code]}</SelectItem>
            ))}
          </SelectContent>
        </Select>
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
