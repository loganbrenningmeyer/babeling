"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { definitionSelectionClass, pageStyles, type ReaderPageStyle } from "@/lib/appearance";
import preview from "../home/PreviewColors.module.css";
import { palette } from "@/lib/palette";
import { LANG_COLOR_BY_CODE, TRANSLATION_LANGS } from "@/types/langs";

type Paint = "backgroundColor" | "color" | "borderTopColor" | "stroke";
type Sample = { label: string; token?: string; classes?: string; paint?: Paint };
const token = (label: string, name: string): Sample => ({ label, token: name });
const utility = (label: string, classes: string, paint: Paint = "backgroundColor"): Sample =>
  ({ label, classes, paint });
const names = { en: "English", fr: "French", es: "Spanish", de: "German", it: "Italian" };
const styles = { paper: "Paper", softWhite: "Soft white", dark: "Dark" };


// Read the unpremultiplied channels so a low-opacity tint keeps its original RGB.
function hex(color: string, probe: HTMLElement) {
  probe.style.color = `color(from ${color} srgb r g b)`;
  const channels = getComputedStyle(probe).color.match(/-?[\d.]+(?:e[+-]?\d+)?/gi);
  if (!channels || channels.length < 3) return color;
  return "#" + channels.map(channel => Math.round(Math.max(0, Math.min(1, Number(channel))) * 255)
    .toString(16).padStart(2, "0")).join("").toUpperCase();
}

function group(title: string, samples: Sample[], example: ReactNode) {
  return { title, samples, example };
}

function interfaceGroups() {
  return [
    group("Index Blue & actions", [
      token("Index Blue", "index-blue"), token("Headline, preview rule & active dot", "index-blue"), token("Button", "primary"), token("Button text", "primary-foreground"),
      token("Hover", "primary-hover"), token("Outline", "primary-border"), token("Focus ring", "ring"), utility("Headline lettering", "text-white", "color"),
      token("Soft fill", "primary-subtle"), token("Soft fill text", "primary-subtle-foreground"),
    ], <>
      <span className="border-l-4 border-index-blue pl-3 font-serif text-2xl">Read <em>side by side.</em></span>
      <span className="bg-index-blue px-3 py-1 font-serif text-xl text-primary-foreground italic">made simple.</span>
      <span className="bg-primary px-3 py-2 text-primary-foreground hover:bg-primary-hover">Continue reading</span>
    </>),
    group("Text & icons", [
      token("Body", "foreground"), token("Caption", "muted-foreground"), token("Secondary", "secondary-foreground"),
      token("On accent", "accent-foreground"), token("Card", "card-foreground"), token("Raised panel", "elevated-foreground"),
      token("Popover", "popover-foreground"),
    ], <>
      <span className="font-serif text-2xl">Alice’s Adventures in Wonderland</span>
      <span className="text-muted-foreground">Lewis Carroll</span><span className="bg-secondary px-2 py-1 text-secondary-foreground">Chapter XII</span>
    </>),
    group("Page & panel backgrounds", ["background", "card", "elevated", "popover", "subtle", "muted", "accent", "secondary"]
      .map((name, i) => token(["Page", "Card", "Raised panel", "Popover", "Inset", "Quiet fill", "Hover", "Secondary"][i], name)), <>
      <span className="bg-muted p-3"><span className="block bg-card px-4 py-2 text-card-foreground">Reading sample</span></span>
      <span className="bg-accent px-3 py-2 text-accent-foreground">Hovered menu item</span>
    </>),
    group("Catalog & reading captions", [
      utility("Book title", "text-[#24231f] dark:text-foreground", "color"), utility("Author", "text-[#66645f] dark:text-muted-foreground", "color"),
      utility("Selected cover", "bg-index-blue/24"), utility("Bookmark trim", "bg-[#faf5e8]"),
      utility("Bookmark fold", "bg-[#193881]"), token("Bookmark", "color-paper-index-blue"),
    ], <>
      <span className="font-serif text-xl text-[#24231f] dark:text-foreground">The Secret Garden</span>
      <span className="text-[#66645f] dark:text-muted-foreground">Frances Hodgson Burnett</span>
    </>),
    group("Rules & fields", [token("Divider", "border"), token("Panel edge", "border-strong"), token("Input", "input"), token("Focus", "ring")], <>
      <span className="border border-input px-4 py-2 text-muted-foreground outline-2 outline-offset-2 outline-ring">Search the catalog</span>
    </>),
  ];
}

function highlightGroups() {
  return [
    group("Reading & vocabulary", [
      utility("Aligned hover", "bg-index-blue/[0.14] dark:bg-index-blue/20"), utility("Held pair", definitionSelectionClass),
      utility("Review word", "bg-index-blue/15"), utility("Speaking", "bg-index-blue/30 dark:bg-index-blue/40"),
      utility("Glossary fallback", "bg-yellow-200/70"), utility("Saved star", "bg-amber-400"),
      utility("Star outline", "text-amber-600 dark:text-amber-400", "color"), utility("Star hover", "text-amber-700 dark:text-amber-500", "color"),
      utility("Source tip", "bg-blue-500/20"), utility("Reference tip", "bg-orange-500/20"),
    ], <>
      <span className="font-serif text-xl">C’est la <span className={definitionSelectionClass}>règle</span>.</span>
      <span className="font-serif text-xl">It’s the <span className={definitionSelectionClass}>rule</span>.</span>
      <span className="text-amber-600 dark:text-amber-400">★ Saved</span>
    </>),
    group("Homepage preview", [utility("Marker ink", "bg-[#efa92c]"), token("Frame", "preview-wash"), token("Matched words", "preview-marker"),
      token("Meaning", "preview-meaning"), token("Import sample", "preview-import")], <>
      <span className="border-l-4 border-index-blue bg-[var(--preview-wash)] p-3 font-serif text-xl">
        The oldest <span className="bg-[var(--preview-marker)]">rule</span> in the book
      </span>
    </>),
    group("Selections & progress", [utility("Review controls", "bg-index-blue/5"), utility("Selected row", "bg-index-blue/10"),
      utility("Row hover", "bg-index-blue/15"), utility("Control edge", "bg-index-blue/30"), utility("Action hover", "bg-index-blue/85")], <>
      <span className="border-b-2 border-index-blue bg-index-blue/10 px-4 py-2 hover:bg-index-blue/15">Selected edition</span>
    </>),
  ];
}

function languageGroups() {
  return TRANSLATION_LANGS.map(code => {
    const c = LANG_COLOR_BY_CODE[code];
    return group(names[code], [
      utility("Label", c.text, "color"), utility("Filter fill", c.bg), utility("Chip", c.chip),
      utility("Chip text", c.chip, "color"), utility("Chip edge", c.chip, "borderTopColor"),
      utility("Accent", c.accent), utility("Focus & border", c.border, "borderTopColor"),
      utility("Stroke", c.stroke, "stroke"), utility("Progress", c.progress), utility("Playback", c.highlight),
    ], <>
      <span className={`px-3 py-2 underline decoration-2 underline-offset-4 ${c.text} ${c.bg}`}>{names[code]}</span>
      <span className={`border px-2 py-1 font-mono uppercase ${c.chip}`}>{code}</span>
      <span className={`px-1 ${c.highlight}`}>Playing aloud</span>
      <span className="h-1.5 w-24 bg-muted"><span className={`block h-full w-2/3 ${c.progress}`} /></span>
    </>);
  });
}

function feedbackGroups() {
  const messages = { info: "Preparing your book", success: "Word saved", warning: "No pages selected", destructive: "Import failed" };
  return [
    ...Object.entries(messages).map(([key, message]) => group(key[0].toUpperCase() + key.slice(1), [
      token("Solid", key), token("On solid", key + "-foreground"), token("Tint", key + "-subtle"),
      token("On tint", key + "-subtle-foreground"), token("Border", key + "-border"),
    ], <>
      <span className="px-3 py-1" style={{ background: `var(--${key})`, color: `var(--${key}-foreground)` }}>{message}</span>
      <span className="border px-3 py-1" style={{ background: `var(--${key}-subtle)`, color: `var(--${key}-subtle-foreground)`, borderColor: `var(--${key}-border)` }}>{message}</span>
    </>)),
    group("Practice answers", [utility("Correct", "bg-emerald-500/10"), utility("Correct edge", "bg-emerald-500"),
      utility("Incorrect", "bg-rose-500/10"), utility("Incorrect edge", "bg-rose-500")], <>
      <span className="border border-emerald-500 bg-emerald-500/10 px-3 py-2">Correct</span>
      <span className="border border-rose-500 bg-rose-500/10 px-3 py-2 text-muted-foreground">Try again</span>
    </>),
    group("Recent documents", [utility("Error fill", "bg-red-50"), utility("Error edge", "bg-red-200"), utility("Error text", "bg-red-700")], <>
      <span className="border border-red-200 bg-red-50 px-3 py-2 text-red-700">Couldn’t load recent documents</span>
    </>),
  ];
}

function sidebarGroups() {
  const series = [1, 2, 3, 4, 5];
  return [
    group("Sidebar", [token("Panel", "sidebar"), token("Text", "sidebar-foreground"), token("Action", "sidebar-primary"),
      token("Action text", "sidebar-primary-foreground"), token("Active row", "sidebar-accent"), token("Active text", "sidebar-accent-foreground"),
      token("Divider", "sidebar-border"), token("Focus", "sidebar-ring")], <>
      <div className="border border-sidebar-border bg-sidebar p-2 text-sidebar-foreground">Contents
        <div className="mt-2 bg-sidebar-accent px-3 py-1 text-sidebar-accent-foreground">Chapter I · Down the Rabbit-Hole</div>
      </div>
    </>),
    group("Chart series", series.map(i => token("Series " + i, "chart-" + i)), <>
      {series.map(i => <span key={i} className="flex items-center gap-2"><span className="size-3" style={{ background: `var(--chart-${i})` }} />Series {i}</span>)}
    </>),
  ];
}

function printGroups() {
  const samples = Object.entries(palette).map(([key, value]) =>
    token(key.replace(/([A-Z])/g, " $1").replace(/^./, c => c.toUpperCase()), value.slice(6, -1)));
  return [
    group("Fixed inks & artwork", samples.filter(s => !s.token?.startsWith("color-paper-")), <>
      <span className="bg-paper px-4 py-2 font-serif text-2xl text-ink">The <em className="bg-ochre">Secret</em> Garden</span>
      <span>Use <code>palette.ochre</code> for SVG fills or <code>bg-ochre</code> for backgrounds.</span>
    </>),
    group("Reader paper originals", samples.filter(s => s.token?.startsWith("color-paper-")), <>
      <span className="border border-paper-rule bg-paper-surface p-3 font-serif text-xl text-paper-ink">
        A <span className="bg-paper-selection">word</span> on paper <span className="text-paper-index-blue">→</span>
      </span>
    </>),
  ];
}

const groups = Object.entries({
  Interface: interfaceGroups(), Highlights: highlightGroups(), Languages: languageGroups(),
  Feedback: feedbackGroups(), "Sidebar & charts": sidebarGroups(), Print: printGroups(),
}).flatMap(([category, entries]) => entries.map(entry => ({ ...entry, category })));
const categories = ["All", ...new Set(groups.map(group => group.category))];
const uses = groups.flatMap(({ category, title, samples }) =>
  samples.map(sample => ({ ...sample, category, title })));
type Usage = typeof uses[number];

function usageName(use: Usage, style: ReaderPageStyle) {
  if (use.token) return "--" + use.token;
  const classes = use.classes?.split(" ") ?? [];
  const dark = classes.filter(c => c.startsWith("dark:")).map(c => c.slice(5));
  const active = style === "dark" && dark.length ? dark : classes;
  const prefix = { color: "text-", borderTopColor: "border-", stroke: "stroke-", backgroundColor: "bg-" };
  return active.find(c => c.startsWith(prefix[use.paint ?? "backgroundColor"]));
}

function Swatch({ color, aliases, style }: { color: string; aliases: Usage[]; style: ReaderPageStyle }) {
  const first = aliases[0];
  const label = first.category === "Languages" ? `${first.title} ${first.label.toLowerCase()}` : first.label;
  return <li className="min-w-0">
    <div aria-hidden className="aspect-square outline-1 -outline-offset-1 outline-foreground/10" style={{ backgroundColor: color }} />
    <code className="mt-2 block font-mono text-xs font-medium sm:text-sm" data-hex>{color}</code>
    <details className="mt-1 text-xs">
      <summary className="cursor-pointer text-index-blue hover:underline">
        {label}
        {aliases.length > 1 && <span className="ml-1 text-muted-foreground">({aliases.length} uses)</span>}
      </summary>
      <ul className="mt-2 divide-y divide-border border-y border-border">
        {aliases.map(use => <li key={use.title + use.label} className="py-2 [overflow-wrap:anywhere]">
          <span className="block text-muted-foreground">{use.title}</span>
          <span className="block font-medium">{use.label}</span>
          <code className="text-[11px]">{usageName(use, style)}</code>
        </li>)}
      </ul>
    </details>
  </li>;
}

export function SharedPalette() {
  const [style, setStyle] = useState<ReaderPageStyle>("paper");
  const [active, setActive] = useState("All");
  const [colors, setColors] = useState(new Map<string, Usage[]>());
  const probes = useRef<HTMLDivElement>(null);

  // Group before filtering so every swatch retains its complete list of aliases.
  useEffect(() => {
    const root = probes.current;
    if (!root) return;
    const frame = requestAnimationFrame(() => {
      const resolved = new Map<string, Usage[]>();
      const converter = document.createElement("span");
      root.append(converter);
      uses.forEach((use, i) => {
        const color = getComputedStyle(root.children[i])[use.paint ?? "backgroundColor"];
        const value = hex(color, converter);
        const aliases = resolved.get(value) ?? [];
        aliases.push(use);
        resolved.set(value, aliases);
      });
      converter.remove();
      setColors(resolved);
    });
    return () => cancelAnimationFrame(frame);
  }, [style]);

  const visible = (item: { category: string }) => active === "All" || item.category === active;
  return <section id="palette" className="scroll-mt-16 border-b border-border py-6" aria-labelledby="shared-palette">
    <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
      <h2 id="shared-palette" className="text-lg font-semibold">Color palette</h2>
      <div role="group" aria-label="Palette page style" className="flex divide-x divide-border border border-border">
        {pageStyles.map(s => <button type="button" key={s} aria-pressed={style === s} onClick={() => setStyle(s)}
          className="cursor-pointer px-3 py-2 text-sm hover:bg-muted aria-pressed:bg-foreground aria-pressed:text-background">{styles[s]}</button>)}
      </div>
    </div>
    <div role="group" aria-label="Color usage" className="mb-3 flex flex-wrap gap-x-5 gap-y-1">
      {categories.map(name => <button type="button" key={name} aria-pressed={name === active} onClick={() => setActive(name)}
        className="cursor-pointer border-b-2 border-transparent py-2 text-sm hover:text-index-blue aria-pressed:border-index-blue aria-pressed:text-index-blue">{name}</button>)}
    </div>
    <div data-page-style={style} className={`${preview.colors} border border-border bg-background px-3 text-foreground sm:px-5`}>
      <div hidden ref={probes}>
        {uses.map(use => <span key={use.title + use.label} className={use.classes}
          style={use.token ? { backgroundColor: `var(--${use.token})` } : undefined} />)}
      </div>
      <p className="py-4 text-sm text-muted-foreground">Expand a color to see every name and use. The last two digits of an eight-digit hex code show opacity.</p>
      <ul className="grid grid-cols-2 items-start gap-x-3 gap-y-5 min-[360px]:grid-cols-3 sm:grid-cols-5 lg:grid-cols-7">
        {Array.from(colors).filter(([, aliases]) => aliases.some(visible)).map(([color, aliases]) =>
          <Swatch key={color} color={color} aliases={aliases} style={style} />)}
      </ul>
      <h3 className="mt-8 border-t border-border pt-5 font-semibold">Usage examples</h3>
      {groups.filter(visible).map(({ title, example }) =>
        <section key={title} className="grid items-center gap-3 border-b border-border py-4 last:border-none sm:grid-cols-[12rem_1fr]">
          <h4 className="text-sm font-medium">{title}</h4>
          <div className="flex flex-wrap items-center gap-3 text-sm">{example}</div>
        </section>)}
    </div>
  </section>;
}
