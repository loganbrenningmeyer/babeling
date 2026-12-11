"use client";

import { useId } from "react";
import { ArrowDown, ArrowUp, ChevronDown, Layers, type LucideIcon } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import scopeStyles from "@/components/ScopeControl/ScopeControl.module.css";
import type { SortDirectionAction } from "@/app/hooks/useSortDirection";

type ArrangementChoice<Value extends string> = {
  label: string;
  options: readonly Value[];
  selected: Value;
  labels: Record<Value, string>;
  onChange: (value: Value) => void;
};

function ArrangementLabel({ text }: { text: string }) {
  const arrowIndex = text.indexOf("→");
  if (arrowIndex === -1) return text;

  return <>{text.slice(0, arrowIndex)}<span className="text-[0.75em]">→</span>{text.slice(arrowIndex + 1)}</>;
}

function ChoiceGroup<Value extends string>({ label, options, selected, labels, onChange }: ArrangementChoice<Value>) {
  const groupId = useId();
  return (
    <fieldset className={scopeStyles.choices}>
      <legend className="font-mono"><span className={scopeStyles.headingTint}>{label}</span></legend>
      {options.map(value => (
        <label key={value} className={scopeStyles.scopeRow}>
          <input type="radio" name={groupId} value={value} checked={selected === value}
            onChange={() => onChange(value)} />
          <span><ArrangementLabel text={labels[value]} /></span>
        </label>
      ))}
    </fieldset>
  );
}

function ArrangementMenu<Value extends string>({ choice, icon: Icon, showSelectedLabel = true }: {
  choice: ArrangementChoice<Value>;
  icon?: LucideIcon;
  showSelectedLabel?: boolean;
}) {
  const { label, labels, selected } = choice;
  const selectedLabel = labels[selected];
  const description = `${label}: ${selectedLabel}`;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={description}
          title={description}
          className="inline-flex min-h-8 min-w-0 max-w-full cursor-pointer items-center gap-1 px-1 text-start text-sm text-muted-foreground/80 hover:text-foreground focus-visible:outline-2 focus-visible:outline-index-blue"
        >
          {Icon && <Icon size={18} strokeWidth={1.8} aria-hidden="true" className="shrink-0" />}
          {showSelectedLabel && <span className="min-w-0 [overflow-wrap:anywhere]"><ArrangementLabel text={selectedLabel} /></span>}
          <ChevronDown size={14} aria-hidden="true" className="shrink-0" />
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" sideOffset={4} collisionPadding={8} aria-label={label}
        className={`dropdown-surface w-44 max-w-[calc(100vw-1rem)] p-1.5 max-h-[var(--radix-popover-content-available-height)] overflow-y-auto font-sans ${scopeStyles.menuText}`}>
        <ChoiceGroup {...choice} />
      </PopoverContent>
    </Popover>
  );
}

export function ArrangeBy<Sort extends string, Group extends string>({ sort, group, flipOrder }: {
  sort: ArrangementChoice<Sort>;
  group: ArrangementChoice<Group>;
  flipOrder: SortDirectionAction;
}) {
  const DirectionIcon = flipOrder.reversed ? ArrowDown : ArrowUp;
  return (
    <div className="flex min-w-0 max-w-full flex-wrap items-center gap-x-2 gap-y-1">
      <div className="inline-flex min-w-0 max-w-full items-center">
        <button type="button" onClick={flipOrder.onClick} aria-label={flipOrder.label} title={flipOrder.label}
          className="inline-flex min-h-8 shrink-0 cursor-pointer items-center text-muted-foreground/80 hover:text-foreground focus-visible:outline-2 focus-visible:outline-index-blue">
          <DirectionIcon size={15} strokeWidth={1.5} aria-hidden="true" />
        </button>
        <ArrangementMenu choice={sort} />
      </div>
      <ArrangementMenu choice={group} icon={Layers} showSelectedLabel={group.selected !== "none"} />
    </div>
  );
}
