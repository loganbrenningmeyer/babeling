"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { SignedIn, SignedOut, SignUpButton } from "@clerk/nextjs";
import { Fragment } from "react";
import { ChevronDown } from "lucide-react";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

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
    { href: "/vocabulary", label: m.library.glossary },
  ];
  const publicDestinations = destinations.filter(item => item.href !== "/vocabulary");
  const brandClass = "min-h-10 items-center font-sans text-[19px] font-[650] tracking-[-0.065em] text-foreground";
  const itemClass = "inline-flex min-h-10 items-center font-sans text-[13px] text-foreground hover:underline underline-offset-4";
  const separator = <span aria-hidden="true" className="text-muted-foreground/70">/</span>;

  return (
    <nav data-app-nav className="z-50 bg-background/85 backdrop-blur-xl supports-[backdrop-filter]:bg-background/70">
      <div className="min-h-0 after:block after:border-b after:border-border/80">
        <div className="flex min-h-16 md:flex-wrap items-center gap-x-2 px-3 py-1 sm:gap-x-4 sm:px-4">
          <DropdownMenu>
            <DropdownMenuTrigger className={`group inline-flex shrink-0 gap-1 md:hidden ${brandClass}`}>
              Babeling
              <ChevronDown aria-hidden="true" className="size-4 group-data-[state=open]:rotate-180" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="min-w-40">
              <DropdownMenuItem asChild className="min-h-10">
                <Link href="/" aria-current={pathname === "/" ? "page" : undefined}>{m.nav.home}</Link>
              </DropdownMenuItem>
              <SignedIn>
                {destinations.map(({ href, label }) => (
                  <DropdownMenuItem key={href} asChild className="min-h-10">
                    <Link href={href} aria-current={pathname === href ? "page" : undefined}>
                      <ActiveLabel active={pathname === href}>{label}</ActiveLabel>
                    </Link>
                  </DropdownMenuItem>
                ))}
              </SignedIn>
              <SignedOut>
                {publicDestinations.map(({ href, label }) => href === "/browse" ? (
                  <DropdownMenuItem key={href} asChild><Link href={href}>{label}</Link></DropdownMenuItem>
                ) : (
                  <SignUpButton key={href} mode="modal" signInForceRedirectUrl={href}>
                    <DropdownMenuItem className="min-h-10">{label}</DropdownMenuItem>
                  </SignUpButton>
                ))}
              </SignedOut>
            </DropdownMenuContent>
          </DropdownMenu>
          <Link href="/" aria-current={pathname === "/" ? "page" : undefined} className={`hidden md:inline-flex ${brandClass}`}>
            Babeling
          </Link>
          <div className="hidden flex-wrap items-center gap-x-2 sm:gap-x-4 md:flex">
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
              {publicDestinations.map(({ href, label }) => (
                <Fragment key={href}>
                  {separator}
                  {href === "/browse" ? <Link href={href} className={itemClass}>{label}</Link> : <SignUpButton mode="modal" signInForceRedirectUrl={href}>
                    <button type="button" className={itemClass}>{label}</button>
                  </SignUpButton>}
                </Fragment>
              ))}
            </SignedOut>
          </div>
          <div className="ml-auto flex min-w-0 md:shrink-0 items-center gap-2 sm:gap-3">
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
