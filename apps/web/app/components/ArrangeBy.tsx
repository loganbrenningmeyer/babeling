"use client";

import { useId } from "react";
import { ChevronDown, Layers, ListFilter, type LucideIcon } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import scopeStyles from "@/components/ScopeControl/ScopeControl.module.css";
import readerStyles from "../(protected)/documents/feature/components/Reader/ReaderLayout.module.css";

type ArrangementChoice<Value extends string> = {
  label: string;
  triggerLabel?: string;
  options: readonly Value[];
  selected: Value;
  labels: Record<Value, string>;
  onChange: (value: Value) => void;
};

function ChoiceGroup<Value extends string>({ label, options, selected, labels, onChange }: ArrangementChoice<Value>) {
  const groupId = useId();
  return (
    <fieldset className={scopeStyles.choices}>
      <legend className="font-folio"><span className={scopeStyles.headingTint}>{label}</span></legend>
      {options.map(value => (
        <label key={value} className={scopeStyles.scopeRow}>
          <input type="radio" name={groupId} value={value} checked={selected === value}
            onChange={() => onChange(value)} />
          <span>{labels[value]}</span>
        </label>
      ))}
    </fieldset>
  );
}

function ArrangementMenu<Value extends string>({ choice, icon: Icon }: {
  choice: ArrangementChoice<Value>;
  icon: LucideIcon;
}) {
  const { label, triggerLabel } = choice;
  const description = `${label}: ${choice.labels[choice.selected]}`;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={description}
          title={description}
          className={`relative h-8 cursor-pointer text-muted-foreground/80 focus-visible:outline-2 focus-visible:outline-index-blue ${
            triggerLabel
              ? "inline-flex items-center gap-1 px-1 text-sm hover:underline underline-offset-4"
              : `${readerStyles.underlineControl} grid w-8 place-items-center`
          }`}
        >
          <Icon size={18} strokeWidth={1.8} aria-hidden="true" />
          {triggerLabel && (
            <>
              <span>{triggerLabel}</span>
              <ChevronDown size={14} aria-hidden="true" />
            </>
          )}
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" sideOffset={4} collisionPadding={8} aria-label={label}
        className={`dropdown-surface w-44 max-w-[calc(100vw-1rem)] p-1.5 max-h-[var(--radix-popover-content-available-height)] overflow-y-auto font-ui ${scopeStyles.menuText}`}>
        <ChoiceGroup {...choice} />
      </PopoverContent>
    </Popover>
  );
}

export function ArrangeBy<Sort extends string, Group extends string>({ sort, group }: {
  sort: ArrangementChoice<Sort>;
  group: ArrangementChoice<Group>;
}) {
  return (
    <div className="flex shrink-0 items-center gap-2">
      <ArrangementMenu choice={sort} icon={ListFilter} />
      <ArrangementMenu choice={group} icon={Layers} />
    </div>
  );
}
