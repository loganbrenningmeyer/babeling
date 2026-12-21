import { AppSheet } from "@/components/mobile/AppSheet";
import { ChevronDown, Grid2X2, List, Search, SlidersHorizontal } from "lucide-react";
import { Dialog, DialogClose, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { useMessages } from "@/app/hooks/useMessages";
import { getLangColors } from "@/lib/langs";
import { forms, genres, isForm, type BrowseSelection } from "./catalogFacets";
import css from "./AppBrowse.module.css";

type Options = {
  active: string[];
  facets: BrowseSelection;
  query: string;
  sortBy: "title" | "author";
  groupChoice: "language" | "genre" | "none" | null;
  list: boolean;
  reversed: boolean;
  expandedShelf: string;
};

// Remember discovery choices for the current web view, including reader back
// navigation. Never retain a user's private library status or upload.
let lastOptions: Options | undefined;
export function browseOptions() {
  return lastOptions;
}
export function rememberBrowse(options: Options) {
  lastOptions = options;
}

type Controls = Omit<Options, "groupChoice" | "expandedShelf"> & {
  available: Set<string>;
  languages: string[];
  name: (lang: string) => string;
  toggle: (lang: string) => void;
  clearLanguages: () => void;
  changeFacets: (value: BrowseSelection) => void;
  changeQuery: (query: string) => void;
  changeSort: (field: Options["sortBy"]) => void;
  flip: () => void;
  grouping: NonNullable<Options["groupChoice"]>;
  changeGrouping: (value: Options["groupChoice"]) => void;
  hideSaved: boolean;
  toggleSaved?: () => void;
  heading: string;
  changeList: (list: boolean) => void;
};

// Do not open the first native picker when Radix moves focus into a sheet.
export function focusSheet(event: Event) {
  event.preventDefault();
  if (event.currentTarget instanceof HTMLElement) event.currentTarget.focus();
}

export function BrowseChoice({ title, value, choices, name, choose, disabled }: {
  title: string;
  value: string;
  choices: readonly string[];
  name: (value: string) => string;
  choose?: (value: string) => void;
  disabled?: boolean;
}) {
  return (
    <label className={css.choice}>
      {title}
      <span className="ms-auto flex min-w-0 items-center gap-1">
        <span className="truncate">{name(value)}</span>
        {choose && <ChevronDown size={15} className="shrink-0" aria-hidden />}
      </span>
      <select aria-label={title} value={value} disabled={disabled || !choose}
        onChange={e => choose?.(e.currentTarget.value)}>
        {choices.map(v => <option key={v} value={v}>{name(v)}</option>)}
      </select>
    </label>
  );
}

export function AppBrowseControls(props: Controls) {
  const { active, facets, available, query, grouping, reversed, sortBy, list } = props;
  const { browse: copy, library } = useMessages();
  const labels: Record<string, string> = copy.genres;
  const groups = { none: copy.noGrouping, language: copy.originalLanguageGroup, genre: copy.byGenre };
  const hasFilters = !!(facets.form || facets.genre || props.hideSaved);
  const filterTitle = [copy.formLabel, copy.byGenre, library.sortBy].join(" · ");
  const ViewIcon = list ? Grid2X2 : List;
  const sortOptions = {
    title: `${library.title} (${library.alphabeticalAscending})`, titleRev: `${library.title} (${library.alphabeticalDescending})`,
    author: `${library.author} (${library.alphabeticalAscending})`, authorRev: `${library.author} (${library.alphabeticalDescending})`,
  };
  const genreOptions = Array.from(new Set([...genres, ...available])).filter(v => available.has(v) && !isForm(v));
  return (
    <>
      <div className="flex gap-2.5">
        <label className={css.search}>
          <Search size={19} strokeWidth={1.8} aria-hidden />
          <input type="search" enterKeyHint="search" placeholder={copy.searchLabel} aria-label={copy.searchLabel}
            value={query} onChange={e => props.changeQuery(e.target.value)}
            onKeyDown={e => { if (e.key === "Enter") e.currentTarget.blur(); }} />
        </label>
        <Dialog>
          <DialogTrigger className={css.filters} data-active={hasFilters || undefined} aria-label={filterTitle}>
            <SlidersHorizontal size={20} strokeWidth={1.75} aria-hidden />
          </DialogTrigger>
          <AppSheet className={css.sheet} onOpenAutoFocus={focusSheet} aria-describedby={undefined}>
            <DialogTitle className="pe-10 font-serif text-2xl">{copy.display}</DialogTitle>
            <div>
              <BrowseChoice title={copy.formLabel} value={facets.form ?? ""}
                choices={["", ...forms.filter(v => available.has(v))]}
                name={v => v ? labels[v] ?? v : library.all}
                choose={v => props.changeFacets({ ...facets, form: v || undefined })} />
              <BrowseChoice title={copy.byGenre} value={facets.genre ?? ""} choices={["", ...genreOptions]}
                name={v => v ? labels[v] ?? v : library.all}
                choose={v => props.changeFacets({ ...facets, genre: v || undefined })} />
              <BrowseChoice title={library.sortBy} value={sortBy + (reversed ? "Rev" : "")}
                choices={Object.keys(sortOptions)} name={v => sortOptions[v as keyof typeof sortOptions]}
                choose={v => {
                  props.changeSort(v.startsWith("title") ? "title" : "author");
                  if (reversed !== v.endsWith("Rev")) props.flip();
                }} />
              <BrowseChoice title={copy.groupBy} value={grouping}
                choices={Object.keys(groups)} name={v => groups[v as keyof typeof groups]}
                choose={v => props.changeGrouping(v as keyof typeof groups)} />
              {props.toggleSaved && (
                <label className={css.choice}>
                  {copy.hideLibraryBooks}
                  <input type="checkbox" className="ms-auto size-5 accent-index-blue"
                    checked={props.hideSaved} onChange={props.toggleSaved} />
                </label>
              )}
            </div>
            <div className="flex items-center gap-3">
              <button type="button" className="min-h-11 flex-1 text-sm text-index-blue"
                onClick={() => {
                  props.clearLanguages();
                  props.changeFacets({});
                  if (props.hideSaved) props.toggleSaved?.();
                  props.changeGrouping(null);
                  props.changeSort("title");
                  if (reversed) props.flip();
                }}>{copy.clearFilters}</button>
              <DialogClose className={css.action}>{library.close}</DialogClose>
            </div>
          </AppSheet>
        </Dialog>
        <button type="button" data-feedback className={css.filters}
          aria-label={list ? copy.covers : copy.compactList} onClick={() => props.changeList(!list)}>
          <ViewIcon size={20} strokeWidth={1.8} aria-hidden />
        </button>
      </div>
      <div className={css.languages} role="group" aria-label={copy.originalLanguageGroup}>
        <button aria-pressed={!active.length} onClick={props.clearLanguages}>{library.all}</button>
        {props.languages.map(code => {
          const chosen = active.includes(code);
          const colors = getLangColors(code);
          return (
            <button key={code} aria-pressed={chosen} onClick={() => props.toggle(code)}
              aria-label={copy.originalLanguage.replace("{language}", props.name(code))}
              className={chosen ? colors?.chip : ""}>
              {!chosen && <span className={colors?.progress} />}
              {props.name(code)}
            </button>
          );
        })}
      </div>
      {grouping === "none" && <h2 className={css.results}>{props.heading}</h2>}
    </>
  );
}
