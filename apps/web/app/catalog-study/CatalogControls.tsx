"use client";

import { Plus } from "lucide-react";
import { TabbedInputCard } from "../(protected)/browse/feature/components/TabbedInputCard";
import { Dialog, DialogTrigger, DialogTitle, DialogContent, DialogDescription } from "@/components/ui/dialog";
import { en } from "../i18n/messages";
import styles from "./Study.module.css";

export function CatalogControls() {
  return <div className={styles.controls}>
    <span>Reading in <strong>Spanish</strong></span>
    <Dialog>
      <DialogTrigger className={styles.add}><Plus aria-hidden size={15} /> Add a text</DialogTrigger>
      <DialogContent className="max-sm:inset-0 max-sm:h-dvh max-sm:max-w-none max-sm:translate-0 max-sm:content-start overflow-y-auto rounded-none sm:max-w-3xl">
        <DialogTitle className="mr-6 font-serif text-3xl font-normal">Add a text</DialogTitle>
        <DialogDescription className="text-sm">Preview the three input modes. Files and pasted text stay on this device.</DialogDescription>
        <TabbedInputCard langLabels={en.langs} uploadMsgs={en.upload}/>
      </DialogContent>
    </Dialog>
  </div>;
}
