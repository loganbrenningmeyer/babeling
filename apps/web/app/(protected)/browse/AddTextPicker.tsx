"use client";

import { useEffect, useState } from "react";
import { useAuth, SignInButton } from "@clerk/nextjs";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { useMessages } from "@/app/hooks/useMessages";
import { TabbedInputCard, type InputSelection } from "./feature/components/TabbedInputCard";
import { preloadImportLanguage } from "./importLanguage";
import inputStyles from "./ReadingInput.module.css";

// Mobile keyboards can shrink the visual viewport while leaving dvh unchanged.
function fitInputDialog(dialog: HTMLDivElement | null) {
  const viewport = window.visualViewport;
  if (!dialog || !viewport) return;

  const resize = () => {
    dialog.style.setProperty("--input-height", `${viewport.height}px`);
    dialog.style.setProperty("--input-offset", `${viewport.offsetTop}px`);
    dialog.toggleAttribute("data-short-input", viewport.height < 512);
  };

  resize();
  viewport.addEventListener("resize", resize);
  viewport.addEventListener("scroll", resize);
  return () => {
    viewport.removeEventListener("resize", resize);
    viewport.removeEventListener("scroll", resize);
  };
}

export function AddTextPicker({ initial, initialInput, onConfirm }: {
  initialInput?: "find" | "paste";
  initial?: InputSelection;
  onConfirm: (selection: InputSelection | null) => void;
}) {
  const { isSignedIn } = useAuth();
  useEffect(() => isSignedIn ? preloadImportLanguage() : undefined, [isSignedIn]);
  const m = useMessages();
  const copy = m.browse;
  const [inputOpen, setInputOpen] = useState(initialInput !== undefined);

  if (!isSignedIn && !initialInput) return (
    <SignInButton mode="modal" forceRedirectUrl="/browse?input=find" signUpForceRedirectUrl="/browse?input=find">
      <button className={`${inputStyles.selectAction} ${inputStyles.addTextAction}`}>+ {copy.addText}</button>
    </SignInButton>
  );
  return (
    <div className="flex flex-wrap items-center gap-4">
      <Dialog open={inputOpen} onOpenChange={setInputOpen}>
        <DialogTrigger className={`${inputStyles.selectAction} ${inputStyles.addTextAction}`}>
          + {copy.addText}
        </DialogTrigger>
        <DialogContent
          closeLabel={m.library.close}
          aria-describedby={undefined}
          ref={fitInputDialog}
          className={`${inputStyles.dialog} max-h-[calc(var(--input-height,100dvh)-1rem)] grid-rows-[minmax(0,1fr)] overflow-hidden rounded-none p-3 pt-9 sm:max-w-3xl sm:p-6 sm:pt-9`}
        >
          <DialogTitle className="sr-only">{copy.addText}</DialogTitle>
          {isSignedIn ? (
            <TabbedInputCard
              initial={initial ?? (initialInput === "paste" ? { type: "text", text: "" } : undefined)}
              langLabels={m.langs}
              uploadMsgs={m.upload}
              onConfirm={selection => {
                onConfirm(selection);
                setInputOpen(false);
              }}
            />
          ) : (
            <SignInButton mode="modal" forceRedirectUrl={`/browse?input=${initialInput ?? "find"}`} signUpForceRedirectUrl={`/browse?input=${initialInput ?? "find"}`}>
              <button className="inline-flex min-h-10 cursor-pointer items-center justify-center border border-current px-3 text-sm font-semibold">{copy.signInToAdd}</button>
            </SignInButton>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
