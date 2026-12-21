"use client";

import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { pageNavigation } from "../../lib/pageNavigation";
import { Fragment, type ReactNode } from "react";
import { LANG_COLOR_BY_CODE } from "@/types/langs";
import { CircleQuestionMark, Keyboard, Opacity, Volume2 } from "lucide-react";
import { ReaderPanel } from "../Reader/ReaderPanel";
import { useMessages } from "@/app/hooks/useMessages";
import scopeStyles from "@/components/ScopeControl/ScopeControl.module.css";
import type { ReaderPageStyle } from "../../hooks/useReaderPageStyle";
import layout from "../Reader/ReaderLayout.module.css";

function ShortcutRows({ rows }: { rows: { action: string; keys: string[] }[] }) {
  return (
    <dl className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 p-1.5">
      {rows.map(({ action, keys }) => (
        <Fragment key={action}>
          <dt>{action}</dt>
          <dd dir="ltr" className="flex items-center justify-end gap-1 whitespace-nowrap">
            {keys.map(key => key === "+" ? (
              <span key={key} className="text-muted-foreground">{key}</span>
            ) : (
              <kbd key={key} className="min-w-5 border border-border px-1 text-center font-mono text-xs leading-5">{key}</kbd>
            ))}
          </dd>
        </Fragment>
      ))}
    </dl>
  );
}

type Language = keyof typeof LANG_COLOR_BY_CODE;

function ControlTip({ text, icon: Icon }: { text: string; icon: typeof Volume2 }) {
  const [before, after] = text.split("{icon}");
  return (
    <>
      {before}<Icon aria-hidden="true" className="inline-block size-4 align-text-bottom text-index-blue" />{"\u00a0"}{after}
    </>
  );
}

function TouchSection({ heading, tips, language }: { heading: string; tips: ReactNode[]; language?: Language }) {
  const colors = language && LANG_COLOR_BY_CODE[language];
  const tint = colors
    ? `border-s-2 border-b border-s-current px-1.5 py-px ${colors.highlight} ${colors.text} ${colors.border}`
    : scopeStyles.headingTint;
  return (
    <section className={scopeStyles.settingsGroup}>
      <h2 className={`${tint} type-ui-label`}>{heading}</h2>
      {tips.map((tip, index) => (
        <p key={index} className={`${scopeStyles.scopeRow} relative p-1.5`}>{tip}</p>
      ))}
    </section>
  );
}

export function HelpPopover({ pageStyle, inert, mobile }: {
  mobile?: { reading: Language; reference: Language; swipe: boolean };
  pageStyle?: ReaderPageStyle;
  inert: boolean;
}) {
  const { prevArrow, nextArrow } = pageNavigation(useUserPreferences().uiLang);
  const { reader, langs } = useMessages();
  const { touch, shortcutsLabel, shortcutsBlur, pageNav, sourceNav } = reader.helpPopover;
  const localize = (text: string, language: Language) => text.replace("{language}", langs[language]);
  const label = mobile ? touch.label : shortcutsLabel;
  const Icon = mobile ? CircleQuestionMark : Keyboard;

  return (
    <ReaderPanel pageStyle={pageStyle} label={label} trigger={
        <button type="button" inert={inert} aria-label={label} title={label}
          className={`${layout.underlineControl} relative grid size-8 shrink-0 cursor-pointer place-items-center text-index-blue`}>
          <Icon aria-hidden="true" className="size-4" />
        </button>
      }
        className="dropdown-surface w-[19rem] max-h-[var(--radix-popover-content-available-height)] max-w-[calc(100vw-1rem)] overflow-y-auto rounded-none border-0 bg-background p-1.5 font-sans text-sm text-foreground shadow-none ring-1 ring-inset ring-border focus-visible:outline-2 focus-visible:outline-ring motion-reduce:animate-none">
        {mobile ? (
          <>
            {mobile.swipe && <TouchSection heading={pageNav.header} tips={[touch.swipe]} />}
            <TouchSection heading={touch.alignment} tips={[touch.highlight]} />
            <TouchSection language={mobile.reading} heading={localize(touch.controls, mobile.reading)}
              tips={[
                localize(touch.definition, mobile.reading),
                <ControlTip key="listen" text={localize(touch.listen, mobile.reading)} icon={Volume2} />,
              ]} />
            <TouchSection language={mobile.reference} heading={localize(touch.controls, mobile.reference)}
              tips={[<ControlTip key="blur" text={localize(touch.blur, mobile.reference)} icon={Opacity} />]} />
          </>
        ) : (
          <>
            <section className={scopeStyles.settingsGroup}>
              <h2 className={`${scopeStyles.headingTint} type-ui-label`}>{pageNav.header}</h2>
              <ShortcutRows rows={[
                { action: pageNav.prevPage, keys: ["Ctrl / ⌘", "+", prevArrow] },
                { action: pageNav.nextPage, keys: ["Ctrl / ⌘", "+", nextArrow] },
              ]} />
            </section>
            <section className={scopeStyles.settingsGroup}>
              <h2 className={`${scopeStyles.headingTint} type-ui-label`}>{shortcutsBlur}</h2>
              <ShortcutRows rows={[
                { action: sourceNav.revealSent, keys: [nextArrow] },
                { action: sourceNav.hideSent, keys: [prevArrow] },
                { action: sourceNav.revealPar, keys: ["↓"] },
                { action: sourceNav.hidePar, keys: ["↑"] },
              ]} />
            </section>
          </>
        )}
    </ReaderPanel>
  );
}
