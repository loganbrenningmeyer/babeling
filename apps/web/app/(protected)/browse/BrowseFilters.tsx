import { useState } from "react";
import { BookOpen, ChevronDown, Tags, X } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import scopeStyles from "@/components/ScopeControl/ScopeControl.module.css";
import { useMessages } from "@/app/hooks/useMessages";
import style from "./Catalog.module.css";
import { forms, genres, isForm, type BrowseSelection } from "./catalogFacets";

export function BrowseFilters({ available, selected, onChange }: {
  available: Set<string>;
  selected: BrowseSelection;
  onChange: (next: BrowseSelection) => void;
}) {
  const [openMenu, setOpenMenu] = useState<string | null>(null);
  const { browse: copy, library } = useMessages();
  const labels: Readonly<Record<string, string>> = copy.genres;
  const formOptions = forms.filter(value => available.has(value));
  const genreOptions = [...new Set([...genres, ...available])]
    .filter(value => available.has(value) && !isForm(value));
  const button = "inline-flex cursor-pointer items-center focus-visible:outline-2 focus-visible:outline-index-blue";
  const muted = "text-muted-foreground hover:text-foreground";
  const active = "border-index-blue bg-index-blue/10 text-index-blue hover:bg-index-blue/15";
  function isSelected(value: string) {
    return value === selected.form || value === selected.genre;
  }
  function toggle(value: string) {
    setOpenMenu(null);
    const next = isSelected(value) ? undefined : value;
    if (isForm(value)) onChange({ ...selected, form: next });
    else onChange({ ...selected, genre: next });
  }
  function option(value: string, inMenu = false) {
    const pressed = isSelected(value);
    return (
      <button key={value} type="button" aria-pressed={pressed} className={`${button} min-h-10 ${inMenu ? scopeStyles.scopeRow : `${muted} ${style.filterOption}`}`} onClick={() => toggle(value)}>
        <span className={inMenu ? undefined : `inline-flex min-h-8 items-center gap-1 border ${pressed ? active : "border-border"}`}>
          {labels[value] ?? value}
          {pressed && !inMenu && <X size={14} aria-hidden className="shrink-0" />}
        </span>
      </button>
    );
  }
  function menu(label: string, items: string[], compact = false) {
    if (!items.length) return null;
    const chosen = items.find(isSelected);
    const name = compact ? label : `${copy.moreFilters} · ${label}`;
    return (
      <Popover open={openMenu === name} onOpenChange={open => setOpenMenu(open ? name : null)}>
        <div className={`inline-flex max-w-full items-center border ${chosen ? active : "border-border hover:bg-muted"}`}>
          <PopoverTrigger aria-label={name}
            className={`${button} min-w-0 min-h-[30px] gap-1 ${chosen ? "ps-1.5 text-index-blue" : `px-[9px] ${muted}`}`}>
            <span className="min-w-0 [overflow-wrap:anywhere]">{chosen ? labels[chosen] ?? chosen : compact ? library.all : copy.moreFilters}</span>
            <ChevronDown size={14} className="shrink-0" aria-hidden />
          </PopoverTrigger>
          {chosen && (
            <button type="button" aria-label={`${copy.clearFilters} · ${labels[chosen] ?? chosen}`}
              className="inline-flex size-[30px] shrink-0 cursor-pointer items-center justify-center text-index-blue hover:bg-index-blue/10 focus-visible:outline-2 focus-visible:outline-index-blue"
              onClick={() => toggle(chosen)}>
              <X size={14} aria-hidden />
            </button>
          )}
        </div>
        <PopoverContent align="end" aria-label={label} collisionPadding={8}
          className={`dropdown-surface max-h-[var(--radix-popover-content-available-height)] w-52 overflow-y-auto p-1.5 font-sans ${scopeStyles.menuText}`}>
          <div className={`${scopeStyles.choices} flex flex-col [&>button]:relative [&>button]:w-full [&>button]:px-1.5 [&>button]:text-start [&>button]:hover:bg-muted [&>button]:focus-visible:-outline-offset-2`}>
            {items.map(value => option(value, true))}
          </div>
        </PopoverContent>
      </Popover>
    );
  }
  const heading = "flex items-center gap-1.5 ps-1 font-mono text-xs font-normal text-muted-foreground @min-[70rem]:ps-1.5";
  return (
    <div className="@container border-t">
      <div className="relative flex flex-wrap items-stretch py-2.5 text-sm">
        <div className={`${style.filterGroups} flex w-full min-w-0 items-stretch gap-x-2`}>
          <div role="group" aria-label={copy.formLabel} className="min-w-0">
            <h2 className={heading}>
              <BookOpen size={14} strokeWidth={1.7} aria-hidden />{copy.formLabel}
            </h2>
            <div className="mt-1 flex min-h-10 flex-wrap items-center gap-x-[5px]">
              {formOptions.slice(0, 2).map(value => option(value))}
              {menu(copy.formLabel, formOptions.slice(2))}
            </div>
          </div>
          <div role="group" aria-label={copy.byGenre} className="min-w-0 max-w-[52%] shrink-0 border-s border-border-strong ps-2 @min-[62rem]:max-w-none @min-[62rem]:shrink">
            <h2 className={heading}>
              <Tags size={14} strokeWidth={1.7} aria-hidden />{copy.byGenre}
            </h2>
            <div className="mt-1 hidden min-h-10 flex-wrap items-center gap-x-[3px] @min-[65rem]:gap-x-[5px] @min-[62rem]:flex">
              {genreOptions.slice(0, 6).map(value => option(value))}
              {menu(copy.byGenre, genreOptions.slice(6))}
            </div>
            <div className="mt-1 flex min-h-10 items-center @min-[62rem]:hidden">
              {menu(copy.byGenre, genreOptions, true)}
            </div>
          </div>
        </div>
        {(selected.form || selected.genre) && (
          <button type="button" aria-label={copy.clearFilters} title={copy.clearFilters}
            className={`ms-auto min-h-10 self-end cursor-pointer items-center text-index-blue hover:underline @min-[30rem]:absolute @min-[30rem]:end-0 @min-[30rem]:top-1.5 @min-[30rem]:inline-flex @min-[30rem]:min-h-6 @min-[30rem]:text-xs ${selected.form && selected.genre ? "inline-flex" : "hidden"}`} onClick={() => onChange({})}>
            {copy.clearFilters}
          </button>
        )}
      </div>
    </div>
  );
}
