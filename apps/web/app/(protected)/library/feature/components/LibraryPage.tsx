"use client";

import { compareLanguages } from "@/types/languageOrder";
import { useMemo, useState } from "react";
import { compareAuthors } from "@/lib/compareAuthors";
import { CollectionTools } from "../../../CollectionTools";
import styles from "../../../Collections.module.css";
import readingGrid from "@/app/components/ReadingGrid.module.css";
import { ReadingShelf } from "@/app/components/ReadingShelf";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { getLangLabel, toUiLang } from "@/app/i18n/messages";
import { useMessages } from "@/app/hooks/useMessages";
import { useSortDirection } from "@/app/hooks/useSortDirection";
import { useChronologicalSort } from "@/app/hooks/useChronologicalSort";
import { ContinueReadingBanner, DocumentRow, DocumentTile, LibraryListHeader } from "./DocumentRow";
import type { LibraryWork } from "../utils/works";

const sortOptions = ["recent", "title", "author"] as const;
const groupOptions = ["none", "original"] as const;
type DocumentSortKey = typeof sortOptions[number];

function lastReadAt(work: LibraryWork) {
  return work.readings[0]?.lastReadAt ?? work.recent.lastOpenedAt;
}

type EntriesProps = { works: LibraryWork[]; onDeleted: (id: number) => void };

export function LibraryPage({ works, onDeleted }: EntriesProps) {
  const m = useMessages();
  const { uiLang } = useUserPreferences();
  const [documentSort, setDocumentSort] = useState<DocumentSortKey>("recent");
  const { direction, label: alphabeticalLabel, flip } = useSortDirection(m.library);
  const { label: recentLabel, flip: flipRecent, order: orderRecent } = useChronologicalSort(m.library.mostRecentlyRead, m.library.leastRecentlyRead, flip);
  const [grouping, setGrouping] = useState<typeof groupOptions[number]>("none");
  const [list, setList] = useState(false);
  const [query, setQuery] = useState("");
  const [personalOnly, setPersonalOnly] = useState(false);
  const normalizedQuery = query.trim().toLocaleLowerCase();

  const filteredWorks = useMemo(() => personalOnly
    ? works.filter(work => !work.recent.catalogBookId)
    : works, [works, personalOnly]);
  const recentWorks = useMemo(() => {
    const lastRead = (work: LibraryWork) => Date.parse(lastReadAt(work) ?? "") || 0;
    return [...filteredWorks].sort((a, b) => lastRead(b) - lastRead(a));
  }, [filteredWorks]);
  const resumeWork = recentWorks.find(work => work.readings.length > 0);

  const sortedDocuments = useMemo(() => {
    if (documentSort === "recent") return orderRecent(recentWorks, lastReadAt);
    const collator = new Intl.Collator(toUiLang(uiLang), { sensitivity: "base" });

    return [...filteredWorks].sort((a, b) => {
      const byAuthor = documentSort === "author" ? compareAuthors(a.authorSortName, b.authorSortName, collator, direction) : 0;
      return byAuthor || direction * collator.compare(a.title ?? "", b.title ?? "");
    });
  }, [filteredWorks, recentWorks, documentSort, direction, orderRecent, uiLang]);

  const visibleWorks = normalizedQuery ? sortedDocuments.filter(work =>
    [work.title, work.author, work.authorSortName, ...work.editions.map(edition => edition.title)]
      .some(value => value?.toLocaleLowerCase().includes(normalizedQuery))
  ) : sortedDocuments;
  const groupedWorks = new Map<string, LibraryWork[]>();
  if (grouping === "original") {
    for (const work of visibleWorks) {
      const group = groupedWorks.get(work.original);
      if (group) group.push(work);
      else groupedWorks.set(work.original, [work]);
    }
  }
  const numbers = new Intl.NumberFormat(toUiLang(uiLang));
  const sections = [...groupedWorks].map(([code, works]) => ({
    code, works, label: getLangLabel(code, m.langs),
  })).sort((a, b) => compareLanguages(a.code, b.code));

  return (
    <div>
      {!normalizedQuery && resumeWork && <ContinueReadingBanner work={resumeWork} />}
      <CollectionTools
        className={`${readingGrid.toolbarGap} flex flex-wrap items-center justify-between gap-3 ${sections.length ? "" : "border-b border-border-strong"}`}
        search={{ query, onChange: setQuery, label: m.library.searchLibrary }}
        filter={{ label: m.library.personalOnly, pressed: personalOnly, onClick: () => setPersonalOnly(value => !value) }}
        view={{ list, setList }}
        flipOrder={documentSort === "recent" ? flipRecent : flip}
        sort={{ label: m.library.sortBy, options: sortOptions, selected: documentSort,
          labels: { recent: recentLabel, title: alphabeticalLabel(m.library.title), author: alphabeticalLabel(m.library.author) },
          onChange: setDocumentSort }}
        group={{ label: m.browse.groupBy, options: groupOptions, selected: grouping,
          labels: { none: m.browse.noGrouping, original: m.library.originalLanguage }, onChange: setGrouping }} />
      {sections.length > 0 ? sections.map(({ code, label, works }) => (
        <ReadingShelf key={code} heading={label} language={code} collapsible
          count={(works.length === 1 ? m.library.oneDocument : m.library.manyDocuments).replace("{count}", numbers.format(works.length))}>
          <LibraryEntries works={works} list={list} onDeleted={onDeleted} />
        </ReadingShelf>
      )) : visibleWorks.length > 0 ? (
        <div className={list ? undefined : "pt-3"}><LibraryEntries works={visibleWorks} list={list} onDeleted={onDeleted} /></div>
      ) : (
        <p role="status" className="border-b border-border py-4 text-sm text-muted-foreground">
          {filteredWorks.length ? m.library.noSearchResults : m.library.noPersonalTexts}
        </p>
      )}
    </div>
  );
}

function LibraryEntries({ works, list, onDeleted }: EntriesProps & { list: boolean }) {
  if (!list) return (
    <ul className={`${styles.books} ${readingGrid.grid}`}>
      {works.map(work => <DocumentTile key={work.key} work={work} onDeleted={onDeleted} />)}
    </ul>
  );
  return <>
    <LibraryListHeader />
    <ul>{works.map(work => <DocumentRow key={work.key} work={work} onDeleted={onDeleted} />)}</ul>
  </>;
}
