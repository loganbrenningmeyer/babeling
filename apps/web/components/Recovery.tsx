"use client";

import Link from "next/link";
import { useUserPreferences } from "./UserPreferencesProvider";
import { recoveryCopy } from "@/app/i18n/recovery";

export function Recovery({ reason }: {
  reason: "catalog" | "book" | "missing" | "crash";
}) {
  const copy = recoveryCopy(useUserPreferences().uiLang);
  return <section className="mx-auto max-w-md px-6 py-20 text-center">
    <h1 role="alert" className="mb-5 text-xl font-semibold">{copy[reason]}</h1>
    <div className="flex flex-wrap items-center justify-center gap-5">
      {reason !== "missing" && <button type="button" className="rounded-full bg-foreground px-5 py-3 text-background"
        onClick={() => window.location.reload()}>{copy.retry}</button>}
      {reason === "catalog" ? <Link href="/" className="underline">{copy.home}</Link>
        : <a href="/browse" className="underline">{copy.browse}</a>}
    </div>
  </section>;
}
