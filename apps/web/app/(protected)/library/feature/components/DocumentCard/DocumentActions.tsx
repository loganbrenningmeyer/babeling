"use client";

import { useRef, useState, type ComponentProps } from "react";
import { Ellipsis, Pencil, Trash2 } from "lucide-react";
import { useMessages } from "@/app/hooks/useMessages";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { renameLibraryDocument } from "../../api/documents";
import { DeleteLibraryItemDialog } from "./DeleteLibraryItemDialog";

type Props = Omit<ComponentProps<typeof DeleteLibraryItemDialog>, "onClose"> & {
  onRenamed: (title: string) => void;
};

export function DocumentActions({ onRenamed, ...props }: Props) {
  const m = useMessages().library;
  const trigger = useRef<HTMLButtonElement>(null);
  const [action, setAction] = useState<"rename" | "delete" | null>(null);
  const [title, setTitle] = useState("");
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  function close() {
    // Return focus to the card menu after either dialog closes.
    setAction(null);
    trigger.current?.focus();
  }

  async function rename(event: React.FormEvent) {
    event.preventDefault();
    const newTitle = title.trim();
    if (!newTitle || pending) return;
    setPending(true);
    setFailed(false);
    try {
      await renameLibraryDocument(props.document.id, newTitle);
      onRenamed(newTitle);
      close();
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="absolute right-2 top-2 z-10 sm:right-3 sm:top-3" onClick={(event) => event.stopPropagation()}>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button ref={trigger} type="button" variant="ghost" size="icon-sm"
            aria-label={`${m.moreOptions} · ${props.document.title}`} title={m.moreOptions}>
            <Ellipsis aria-hidden="true" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent
          align="end"
          onCloseAutoFocus={(event) => {
            // Let the selected dialog take focus when it opens from the menu.
            if (action) event.preventDefault();
          }}
        >
          <DropdownMenuItem onSelect={() => {
            setTitle(props.document.title);
            setFailed(false);
            setAction("rename");
          }}>
            <Pencil />{m.rename}
          </DropdownMenuItem>
          <DropdownMenuItem variant="destructive" onSelect={() => setAction("delete")}>
            <Trash2 />{m.delete}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {action === "delete" && <DeleteLibraryItemDialog {...props} onClose={close} />}
      {action === "rename" && (
        <Dialog open onOpenChange={(open) => { if (!open && !pending) close(); }}>
          <DialogContent showCloseButton={false} aria-describedby={undefined}>
            <DialogHeader><DialogTitle>{m.rename}</DialogTitle></DialogHeader>
            <form className="space-y-4" onSubmit={rename}>
              <label className="grid gap-2 text-sm">
                {m.documentTitle}
                <Input value={title} onChange={(event) => setTitle(event.target.value)}
                  onFocus={(event) => event.target.select()} disabled={pending} required />
              </label>
              {failed && <p role="alert" className="text-sm text-destructive">{m.renameFailed}</p>}
              <DialogFooter>
                <DialogClose asChild><Button type="button" variant="outline" disabled={pending}>{m.cancel}</Button></DialogClose>
                <Button type="submit" disabled={pending || !title.trim()}>{m.rename}</Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}
