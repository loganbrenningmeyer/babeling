"use client";

import { useSyncExternalStore } from "react";
import { palette } from "@/lib/palette";

const paperRoles: Partial<Record<keyof typeof palette, string>> = {
  paperSurface: "Reading surface",
  paperInk: "Text and passage rules",
  paperRule: "Dividers and panel edges",
  paperIndexBlue: "Controls and active underlines",
  paperSelection: "Selected word and its translation",
};

const subscribe = () => () => {};
const serverValue = () => "";

function Swatch({ name, color }: { name: keyof typeof palette; color: string }) {
  const token = color.slice(4, -1);
  const hex = useSyncExternalStore(subscribe,
    () => getComputedStyle(document.documentElement).getPropertyValue(token).trim().toUpperCase(),
    serverValue);
  const label = name.replace(/([A-Z])/g, " $1").toLowerCase();

  return <div>
    <div aria-hidden="true" className="mb-2 border border-border" style={{ backgroundColor: palette.paperSurface }}>
      <div className="h-16 sm:h-20" style={{ backgroundColor: color }} />
    </div>
    <dt className="font-medium first-letter:uppercase">{label}</dt>
    <dd className="font-mono text-xs">{name === "paperSelection" ? "Amber 400 / 25%" : hex}</dd>
    <dd className="mt-1 text-xs text-muted-foreground"><code>bg-{token.slice("--color-".length)}</code></dd>
    <dd className="text-xs text-muted-foreground"><code>palette.{name}</code></dd>
    {paperRoles[name] && <dd className="mt-1 text-sm text-muted-foreground">{paperRoles[name]}</dd>}
  </div>;
}

export function SharedPalette() {
  return <section className="border-b border-border py-6" aria-labelledby="shared-palette">
    <h2 id="shared-palette" className="text-lg font-semibold">Shared color palette</h2>
    <p className="mb-4 mt-1 text-sm text-muted-foreground">
      Use the Tailwind names for backgrounds, text, and borders. For component props or SVG fills, import <code>palette</code> from <code>@/lib/palette</code>.
    </p>
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
      {(Object.keys(palette) as (keyof typeof palette)[]).filter(name => !paperRoles[name]).map(name => <Swatch key={name} name={name} color={palette[name]} />)}
    </dl>
    <h3 id="palette" className="mb-3 mt-6 font-semibold">Reader · Paper theme</h3>
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
      {(Object.keys(paperRoles) as (keyof typeof palette)[]).map(name => <Swatch key={name} name={name} color={palette[name]} />)}
    </dl>
  </section>;
}
