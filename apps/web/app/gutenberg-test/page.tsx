"use client";

import styles from "../(protected)/browse/ReadingInput.module.css";
import { ReadingInput } from "../(protected)/browse/ReadingInput";

import { useState } from "react";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { useMessages } from "../hooks/useMessages";
import { TabbedInputCard, type InputSelection } from "../(protected)/browse/feature/components/TabbedInputCard";

export default function GutenbergTestPage() {
  const m = useMessages();
  const [open, setOpen] = useState(false);
  const [selection, setSelection] = useState<InputSelection>();
  return (
    <section className="mx-auto max-w-4xl px-4 py-10 sm:px-8">
      <h1 className="mb-2 font-serif text-4xl">Gutenberg catalog search</h1>
      <p className="mb-6 font-sans text-muted-foreground">
        Search the local catalog by title or author. Try “Jules Verne” with French selected.
      </p>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogTrigger className={styles.selectAction}>+ {m.browse.addText}</DialogTrigger>
        <DialogContent aria-describedby={undefined} className={`${styles.dialog} rounded-none pt-10 sm:max-w-3xl`}>
          <DialogTitle className="sr-only">{m.browse.addText}</DialogTitle>
          <TabbedInputCard initial={selection} langLabels={m.langs} uploadMsgs={m.upload} onConfirm={draft => {
            setSelection(draft);
            setOpen(false);
          }} />
        </DialogContent>
      </Dialog>
      {selection && <ReadingInput selection={selection} />}
    </section>
  );
}
