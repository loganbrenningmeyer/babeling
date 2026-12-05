"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { SignedIn, SignedOut, SignUpButton } from "@clerk/nextjs";
import { Fragment } from "react";

import { ThemeToggle } from "@/components/ThemeToggle";
import { UserMenu } from "@/components/UserMenu";
import { useMessages } from "@/app/hooks/useMessages";

export function ActiveLabel({ active, children }: { active: boolean; children: string }) {
  return (
    <span style={active ? {
      textDecoration: "underline 2px currentColor",
      textUnderlineOffset: "4px",
    } : undefined}>
      {children}
    </span>
  );
}

export function AppNav() {
  const m = useMessages();
  const pathname = usePathname();
  const destinations = [
    { href: "/browse", label: m.nav.browse },
    { href: "/library", label: m.nav.library },
    { href: "/review", label: m.nav.review },
  ];
  const itemClass = "inline-flex min-h-10 items-center font-navigation text-[13px] text-foreground hover:underline underline-offset-4";
  const separator = <span aria-hidden="true" className="text-muted-foreground/70">/</span>;

  return (
    <nav data-app-nav className="z-50 bg-background/85 backdrop-blur-xl supports-[backdrop-filter]:bg-background/70">
      <div className="min-h-0 after:block after:border-b after:border-border/80">
        <div className="flex min-h-16 flex-wrap items-center gap-x-2 px-3 py-1 sm:gap-x-4 sm:px-4">
          <Link href="/" aria-current={pathname === "/" ? "page" : undefined} className="inline-flex min-h-10 items-center font-ui text-[19px] font-[650] tracking-[-0.065em] text-foreground">
            <ActiveLabel active={pathname === "/"}>Babeling</ActiveLabel>
          </Link>
          <div className="flex flex-wrap items-center gap-x-2 sm:gap-x-4">
            <SignedIn>
              {destinations.map(({ href, label }) => (
                <Fragment key={href}>
                  {separator}
                  <Link
                    href={href}
                    aria-current={href === pathname ? "page" : undefined}
                    className={itemClass}
                  >
                    <ActiveLabel active={href === pathname}>{label}</ActiveLabel>
                  </Link>
                </Fragment>
              ))}
            </SignedIn>
            <SignedOut>
              {destinations.filter(item => item.href !== "/review").map(({ href, label }) => (
                <Fragment key={href}>
                  {separator}
                  <SignUpButton mode="modal" forceRedirectUrl={href} signInForceRedirectUrl={href}>
                    <button type="button" className={itemClass}>{label}</button>
                  </SignUpButton>
                </Fragment>
              ))}
            </SignedOut>
          </div>
          <div className="ml-auto flex shrink-0 items-center gap-2 sm:gap-3">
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
