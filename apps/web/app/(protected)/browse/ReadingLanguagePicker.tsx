import { useBabelingApp } from "@/app/hooks/useBabelingApp";
import { BrowseChoice } from "./AppBrowse";
import { ChevronUp } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import scopeStyles from "@/components/ScopeControl/ScopeControl.module.css";
import { LanguagePair } from "@/app/components/LanguagePair";
import { LanguageOptions } from "./feature/components/LanguageOptions";

type LanguageChoice = {
  label: string;
  languages: readonly string[];
  value: string;
  onChange?: (language: string) => void;
};

export function ReadingLanguagePicker({ source, target, readingIsSource, name, disabled }: {
  source: LanguageChoice;
  target: LanguageChoice;
  readingIsSource: boolean;
  name: (language: string) => string;
  disabled?: boolean;
}) {
  if (useBabelingApp()) {
    return (
      <div>
        {[source, target].map(choice => (
          <BrowseChoice key={choice.label} title={choice.label} value={choice.value}
            choices={choice.languages} name={name} choose={choice.onChange} disabled={disabled} />
        ))}
      </div>
    );
  }
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" disabled={disabled}
          className="group relative z-10 mt-auto flex min-h-7 w-fit cursor-pointer flex-wrap items-center gap-x-1 self-start font-mono text-xs underline-offset-4 hover:[&_[data-language-name]]:underline focus-visible:outline-2 focus-visible:outline-index-blue">
          <LanguagePair
            colorReference
            reading={readingIsSource ? source.value : target.value}
            reference={readingIsSource ? target.value : source.value}
          />
          <ChevronUp aria-hidden="true" size={13} className="group-aria-expanded:rotate-180 motion-safe:transition-transform" />
        </button>
      </PopoverTrigger>
      <PopoverContent side="top" align="start" collisionPadding={12}
        aria-label={`${source.label} / ${target.label}`}
        className="dropdown-surface grid max-h-[var(--radix-popover-content-available-height)] w-fit max-w-[calc(100vw-1.5rem)] gap-2 overflow-y-auto p-2">
        {[source, target].map(choice => (
          <div key={choice.label}>
            <p className={`mb-1 type-ui-label ${scopeStyles.headingTint}`}>{choice.label}</p>
            <LanguageOptions label={choice.label} languages={choice.languages}
              selected={[choice.value]} name={name} abbreviated
              className="flex w-fit max-w-full flex-wrap [&>*]:px-2" onToggle={choice.onChange} />
          </div>
        ))}
      </PopoverContent>
    </Popover>
  );
}
