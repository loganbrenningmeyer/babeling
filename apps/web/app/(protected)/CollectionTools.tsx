"use client";

import { AppSheet } from "@/components/mobile/AppSheet";
import type { ComponentProps } from "react";
import { ArrowDown, ArrowUp, Check, Grid2X2, List, SlidersHorizontal } from "lucide-react";
import { ArrangeBy } from "@/app/components/ArrangeBy";
import { BookSearch } from "@/app/components/BookSearch";
import { ReadingFilterToggle } from "@/app/components/ReadingFilterToggle";
import { ReadingViewSwitch } from "@/app/components/ReadingViewSwitch";
import { Dialog, DialogClose, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { useMessages } from "@/app/hooks/useMessages";
import { useBabelingApp } from "@/app/hooks/useBabelingApp";
import styles from "./Collections.module.css";

type Tools<Sort extends string, Group extends string> = ComponentProps<typeof ArrangeBy<Sort, Group>> & {
  search: ComponentProps<typeof BookSearch>;
  filter?: ComponentProps<typeof ReadingFilterToggle>;
  view?: ComponentProps<typeof ReadingViewSwitch>;
  className: string;
};

function Choices<Value extends string>({ choice }: {
  choice: ComponentProps<typeof ArrangeBy<Value, string>>["sort"];
}) {
  return (
    <fieldset className="min-w-0">
      <legend className="mb-1 text-sm font-medium text-muted-foreground">{choice.label}</legend>
      {choice.options.map(value => (
        <button type="button" key={value} aria-pressed={choice.selected === value}
          className="flex min-h-11 w-full items-center justify-between gap-3 border-b border-border text-start aria-pressed:text-index-blue"
          onClick={() => choice.onChange(value)}>
          {choice.labels[value]}
          {value === choice.selected && <Check aria-hidden size={18} />}
        </button>
      ))}
    </fieldset>
  );
}

export function CollectionTools<Sort extends string, Group extends string>({
  search, sort, group, flipOrder, filter, view, className,
}: Tools<Sort, Group>) {
  const { browse, library } = useMessages();
  const app = useBabelingApp();
  const Direction = flipOrder.reversed ? ArrowDown : ArrowUp;
  const toggle = filter && <ReadingFilterToggle {...filter} />;
  if (!app) return (
    <div className={className}>
      <BookSearch {...search} />
      {toggle}
      <div className={view ? "ml-auto flex min-w-0 max-w-full flex-wrap items-center gap-2" : "ms-auto min-w-0 max-w-full"}>
        <ArrangeBy sort={sort} group={group} flipOrder={flipOrder} />
        {view && <ReadingViewSwitch {...view} />}
      </div>
    </div>
  );

  const label = [sort.label, group.label, filter?.label].filter(Boolean).join(", ");
  return (
    <div className={styles.tools}>
      <BookSearch {...search} />
      <Dialog>
        <DialogTrigger className={styles.tool} aria-label={label}>
          <SlidersHorizontal size={19} aria-hidden />
          {filter?.pressed && <span aria-hidden className="absolute end-1 top-1 size-2 rounded-full bg-index-blue" />}
        </DialogTrigger>
        <AppSheet className={styles.sheet} showCloseButton={false} aria-describedby={undefined}>
          <div className="flex items-center justify-between gap-2">
            <DialogTitle className="font-serif text-2xl">{view ? library.savedReadings : library.glossary}</DialogTitle>
            <DialogClose className="min-h-11 px-2 text-sm font-semibold text-index-blue">{library.close}</DialogClose>
          </div>
          {toggle}
          <div className="relative">
            <Choices choice={sort} />
            <button type="button" className="absolute -top-3 end-0 grid size-11 place-items-center text-index-blue"
              aria-label={flipOrder.label} onClick={flipOrder.onClick}>
              <Direction size={19} aria-hidden />
            </button>
          </div>
          <Choices choice={group} />
        </AppSheet>
      </Dialog>
      {view && (
        <button type="button" className={styles.tool} aria-label={view.list ? browse.covers : browse.compactList}
          onClick={() => view.setList(!view.list)}>
          {view.list ? <Grid2X2 aria-hidden size={19} /> : <List aria-hidden size={21} />}
        </button>
      )}
    </div>
  );
}
