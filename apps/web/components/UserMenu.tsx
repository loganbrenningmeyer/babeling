"use client";

import {
  SignedIn,
  SignedOut,
  SignInButton,
  UserButton,
} from "@clerk/nextjs";
import { Moon, SlidersHorizontal, Sun } from "lucide-react";

import { useThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";

export function UserMenu() {
  const { isDark, label, toggle } = useThemeToggle();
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
