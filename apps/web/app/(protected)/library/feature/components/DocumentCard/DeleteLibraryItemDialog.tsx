"use client";

import { useState } from "react";
import { useMessages } from "@/app/hooks/useMessages";
import { getLangLabel } from "@/app/i18n/messages";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { deleteLibraryItem } from "../../api/documents";
import type { LibraryDocument } from "../../types/document";
import type { LibraryTranslation } from "../../types/translation";

export function DeleteLibraryItemDialog({
  document,
  wholeDocumentOnly = false,
  translations,
  loading,
  error,
  onDeleted,
  onClose,
}: {
  document: LibraryDocument;
  wholeDocumentOnly?: boolean;
  translations: LibraryTranslation[];
  loading?: boolean;
  error?: string | null;
  onClose: () => void;
  onDeleted: (tgtLang?: string) => void;
}) {
  const m = useMessages();
  const [selection, setSelection] = useState<string | null>(wholeDocumentOnly ? "document" : null);
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function confirmDelete() {
    if (selection === null) return;
    setPending(true);
    setFailed(false);
    // A missing target language removes the entire library entry.
    const tgtLang = selection === "document" ? undefined : selection;
    try {
      await deleteLibraryItem(document.id, tgtLang);
      onClose();
      onDeleted(tgtLang);
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !pending) onClose();
      }}
    >
      <DialogContent showCloseButton={false} className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{m.library.deleteFromLibrary}</DialogTitle>
          <DialogDescription className="break-words">{document.title}</DialogDescription>
        </DialogHeader>
        {!wholeDocumentOnly && <fieldset disabled={pending} className="max-h-[45vh] space-y-2 overflow-y-auto">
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
        </fieldset>}
        {selection !== null && (
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {selection === "document"
              ? (document.catalogBookId ? m.library.deleteTextDetail : m.library.deleteUploadDetail)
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
