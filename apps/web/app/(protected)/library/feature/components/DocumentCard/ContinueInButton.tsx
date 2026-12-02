import type { ComponentProps } from "react";
import { ResumeTranslationButton } from "@/app/components/ResumeTranslationButton";
import { useMessages } from "@/app/hooks/useMessages";
import { toUiLang } from "@/app/i18n/messages";
import { cn } from "@/lib/utils";
import { LANG_COLOR_BY_CODE } from "@/types/langs";

type Props = Pick<ComponentProps<typeof ResumeTranslationButton>, "document" | "translation" | "loading" | "className">;

export function ContinueInButton({ document, translation, loading, className }: Props) {
  const m = useMessages();
  // Style a resume action by the translation language / use the original for a new reading.
  const lang = toUiLang(translation?.tgtLang ?? document.srcLang);
  const colors = LANG_COLOR_BY_CODE[lang];

  return (
    <ResumeTranslationButton
      document={document}
      translation={translation}
      loading={loading}
      className={cn("h-auto min-h-9 pt-2 pb-1.5", className)}
    >
      <span>
        {m.library.continueIn}{" "}
        <span className={colors.text}>
          {m.langs[lang]}
        </span>
      </span>
    </ResumeTranslationButton>
  );
}
