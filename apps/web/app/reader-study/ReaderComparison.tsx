"use client";

import Link from "next/link";
import { useState } from "react";
import { ReaderExample } from "../design-language/ReaderExample";
import styles from "./ReaderComparison.module.css";

export function ReaderComparison() {
  const [variant, setVariant] = useState("poster");
  return <article className="mx-auto max-w-[80rem] px-3 py-5 sm:px-8 sm:py-8">
    <div className="flex justify-between"><Link href="/design-language#reader" className="text-sm text-index-blue underline-offset-4 hover:underline">← Design language</Link><Link href="/contents-study" className="text-sm text-index-blue underline-offset-4 hover:underline">Contents sidebar study →</Link></div>
    <div className="mb-4 mt-3 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
      <h1 className="text-2xl font-semibold tracking-tight">Reader study</h1>
      <fieldset className="flex gap-4">
        <legend className="sr-only">Reader design</legend>
        {["current", "modernist", "poster"].map(value => <label key={value} className="relative cursor-pointer py-2 text-sm">
          <input className="peer sr-only" type="radio" name="reader-design" value={value} checked={variant === value} onChange={() => setVariant(value)} />
          <span className="peer-focus-visible:outline-2 peer-focus-visible:outline-offset-4 peer-checked:underline peer-checked:decoration-2 peer-checked:decoration-index-blue underline-offset-4">
            {value === "current" ? "Current" : value === "modernist" ? "Modernist" : "Poster edition"}
          </span>
        </label>)}
      </fieldset>
    </div>
    <div data-reader-study={variant} className={variant === "current" ? undefined : styles.study}>
      <ReaderExample fullPage poster={variant === "poster"} />
    </div>
    <p className="mt-4 max-w-[75ch] text-sm text-muted-foreground">Turn the page to see the second cover, or fold it to focus on the passage. Select <i lang="fr">vent</i> and try the star beside its definition to see the ochre treatments.</p>
  </article>;
}
