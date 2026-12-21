import { AppSheet } from "@/components/mobile/AppSheet";
import type { ReactElement, ReactNode } from "react";
import { X } from "lucide-react";
import { Dialog, DialogClose, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useMessages } from "@/app/hooks/useMessages";
import { useBabelingApp } from "@/app/hooks/useBabelingApp";
import app from "./AppReader.module.css";

export function ReaderPanel({ label, trigger, pageStyle, className, children }: {
  label: string;
  trigger: ReactElement;
  pageStyle?: string;
  className: string;
  children: ReactNode;
}) {
  const m = useMessages();
  const native = useBabelingApp();
  if (!native) return (
    <Popover>
      <PopoverTrigger asChild>{trigger}</PopoverTrigger>
      <PopoverContent data-reader-shortcuts="" data-page-style={pageStyle} align="end" sideOffset={4}
        collisionPadding={8} aria-label={label} className={className}>
        {children}
      </PopoverContent>
    </Popover>
  );

  return (
    <Dialog>
      <DialogTrigger asChild>{trigger}</DialogTrigger>
      <AppSheet data-page-style={pageStyle} aria-describedby={undefined}
        className={app.sheet} overlayClassName="bg-black/25" showCloseButton={false}>
        <header>
          <DialogTitle className="font-serif text-2xl">{label}</DialogTitle>
          <DialogClose aria-label={m.library.close}><X size={19} /></DialogClose>
        </header>
        {children}
      </AppSheet>
    </Dialog>
  );
}
