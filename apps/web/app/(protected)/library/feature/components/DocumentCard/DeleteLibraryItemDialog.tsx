"use client";

import { useState } from "react";
import { Trash2 } from "lucide-react";
import { useMessages } from "@/app/hooks/useMessages";
import { getLangLabel } from "@/app/i18n/messages";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter,
  DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import { deleteLibraryItem } from "../../api/documents";
import type { LibraryDocument } from "../../types/document";
import type { LibraryTranslation } from "../../types/translation";

export function DeleteLibraryItemDialog({ document, translations, loading, error, onDeleted }: {
  document: LibraryDocument;
  translations: LibraryTranslation[];
  loading: boolean;
  error: string | null;
  onDeleted: (tgtLang?: string) => void;
}) {
  const m = useMessages();
  const [open, setOpen] = useState(false);
  const [selection, setSelection] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function confirmDelete() {
    if (selection === null) return;
    setPending(true);
    setFailed(false);
    const tgtLang = selection === "document" ? undefined : selection;
    try {
      await deleteLibraryItem(document.id, tgtLang);
      setOpen(false);
      onDeleted(tgtLang);
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={(nextOpen) => {
      if (pending) return;
      setOpen(nextOpen);
      if (nextOpen) {
        setSelection(null);
        setFailed(false);
      }
    }}>
      <DialogTrigger asChild>
        <Button type="button" variant="ghost" size="icon-sm"
          className="absolute right-2 top-2 z-10 text-muted-foreground hover:text-destructive sm:right-3 sm:top-3"
          aria-label={`${m.library.deleteFromLibrary} · ${document.title}`}
          title={m.library.deleteFromLibrary}>
          <Trash2 aria-hidden="true" />
        </Button>
      </DialogTrigger>
      <DialogContent showCloseButton={false} className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{m.library.deleteFromLibrary}</DialogTitle>
          <DialogDescription className="break-words">{document.title}</DialogDescription>
        </DialogHeader>
        <fieldset disabled={pending} className="max-h-[45vh] space-y-2 overflow-y-auto">
          <legend className="sr-only">{m.library.deleteFromLibrary}</legend>
          <label className="flex cursor-pointer items-center gap-3 rounded-md border p-3 text-sm">
            <input type="radio" name="delete-scope" value="document"
              checked={selection === "document"} onChange={() => setSelection("document")} />
            {m.library.textAndTranslations}
          </label>
          {loading && <p role="status" className="text-sm text-muted-foreground">{m.library.loading}…</p>}
          {error && <p role="alert" className="text-sm text-destructive">{m.library.translationsLoadFailed}</p>}
          {translations.length > 0 && (
            <p className="pt-2 text-xs font-medium text-muted-foreground">{m.library.translations}</p>
          )}
          {translations.map(({ tgtLang }) => (
            <label key={tgtLang} className="flex cursor-pointer items-center gap-3 rounded-md border p-3 text-sm">
              <input type="radio" name="delete-scope" value={tgtLang}
                checked={selection === tgtLang} onChange={() => setSelection(tgtLang)} />
              {getLangLabel(tgtLang, m.langs)}
            </label>
          ))}
        </fieldset>
        {selection !== null && (
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {selection === "document"
              ? m.library.deleteTextDetail
              : m.library.deleteTranslationDetail(getLangLabel(selection, m.langs))}
          </p>
        )}
        {failed && <p role="alert" className="text-sm text-destructive">{m.library.deleteFailed}</p>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline" disabled={pending}>{m.library.cancel}</Button>
          </DialogClose>
          <Button variant="destructive" disabled={pending || selection === null} onClick={confirmDelete}>
            {m.library.delete}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
