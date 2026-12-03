"use client";

import Link from "next/link";
import { SignedIn, SignedOut, SignUpButton } from "@clerk/nextjs";
import { Book, Globe, Languages, Layers } from "lucide-react";

import { ThemeToggle } from "@/components/ThemeToggle";
import { UserMenu } from "@/components/UserMenu";
import { useMessages } from "@/app/hooks/useMessages";

export function AppNav() {
  const m = useMessages();
  const destinations = [
    { href: "/upload", label: m.nav.translate, icon: Languages },
    { href: "/library", label: m.nav.library, icon: Book },
    { href: "/review", label: m.nav.review, icon: Layers },
  ];
  const itemClass = "inline-flex size-11 items-center justify-center gap-2 rounded-md font-ui font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground sm:h-auto sm:w-full sm:px-3 sm:py-2";

  return (
    <nav data-app-nav className="z-50 bg-background/85 backdrop-blur-xl supports-[backdrop-filter]:bg-background/70">
      <div className="min-h-0 after:block after:border-b after:border-border/80">
        <div className="flex h-16 w-full min-w-0 items-center justify-between gap-2 px-3 sm:grid sm:grid-cols-[1fr_auto_1fr] sm:px-4">
          <div className="flex min-w-0 justify-start">
            <Link
              href="/"
              aria-label="Babeling"
              className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg bg-foreground text-background shadow-sm"
            >
              <Globe className="size-5" aria-hidden="true" />
            </Link>
          </div>

          <div className="grid auto-cols-fr grid-flow-col gap-1 text-sm sm:gap-2">
            <SignedIn>
              {destinations.map(({ href, label, icon: Icon }) => (
                <Link key={href} href={href} title={label} className={itemClass}>
                  <Icon aria-hidden="true" className="size-5 sm:size-4" />
                  <span className="sr-only sm:not-sr-only">{label}</span>
                </Link>
              ))}
            </SignedIn>
            <SignedOut>
              {destinations.filter(item => item.href !== "/review").map(({ href, label, icon: Icon }) => (
                <SignUpButton key={href} mode="modal" forceRedirectUrl={href} signInForceRedirectUrl={href}>
                  <button type="button" title={label} className={itemClass}>
                    <Icon aria-hidden="true" className="size-5 sm:size-4" />
                    <span className="sr-only sm:not-sr-only">{label}</span>
                  </button>
                </SignUpButton>
              ))}
            </SignedOut>
          </div>

          <div className="flex shrink-0 items-center justify-end gap-2 sm:gap-3">
            <SignedOut>
              <ThemeToggle />
            </SignedOut>
            <UserMenu />
          </div>
        </div>
      </div>
    </nav>
  );
}
