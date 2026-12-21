import { compareLanguages } from "@/types/languageOrder";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { LoaderCircle, Plus } from "lucide-react";
import { getLangLabel } from "@/app/i18n/messages";
import { useMessages } from "@/app/hooks/useMessages";
import { saveReadProgress } from "@/app/(protected)/documents/feature/api/readProgress";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

export function AddTranslationMenu({ documentId, languages, triggerClassName, showLabel = false }: {
  documentId: number;
  triggerClassName: string;
  showLabel?: boolean;
  languages: string[];
}) {
  const m = useMessages();
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function openLanguage(lang: string) {
    setPending(true);
    setFailed(false);
    try {
      const progress = await saveReadProgress({
        documentId, tgtLang: lang, currentPageNumber: 1, createOnly: true,
      });
      router.push(`/documents/${documentId}?page=${progress.current_page_number}&tgt=${lang}`);
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button
            type="button"
            disabled={pending}
            aria-busy={pending}
            title={m.library.addTranslation}
            aria-label={m.library.addTranslation}
            onClick={(event) => event.stopPropagation()}
            className={`${triggerClassName} cursor-pointer text-muted-foreground hover:bg-accent focus-visible:ring-2`}
          >
            {pending ? <LoaderCircle aria-hidden="true" className="size-4 animate-spin" /> : <Plus aria-hidden="true" className="size-4" />}
            {showLabel && m.library.addTranslation}
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" onClick={(event) => event.stopPropagation()}>
          <DropdownMenuLabel>{m.library.translateInto}</DropdownMenuLabel>
          {[...languages].sort(compareLanguages).map((lang) => (
            <DropdownMenuItem
              key={lang}
              onSelect={() => void openLanguage(lang)}
            >
              {getLangLabel(lang, m.langs)}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
      {failed && <p role="alert" className="text-sm text-destructive">{m.library.addTranslationFailed}</p>}
    </>
  );
}
