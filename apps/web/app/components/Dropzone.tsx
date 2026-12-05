"use client";

import * as React from "react";
import { cn } from "@/lib/utils";


type DropzoneProps = {
  className?: string;
  onFiles: (files: FileList) => void;
  children?: React.ReactNode;
}

export function Dropzone({
  className,
  onFiles,
  children,
}: DropzoneProps) {
  const [over, setOver] = React.useState(false);
  const dragDepth = React.useRef(0);

  return (
    <div
      className={cn(
        "transition-colors motion-reduce:transition-none",
        className,
        over
          ? "bg-index-blue/10 outline-2 -outline-offset-2 outline-index-blue"
          : "hover:bg-foreground/5 has-focus-visible:bg-foreground/5"
      )}
      onDragEnter={(e) => {
        e.preventDefault();
        e.stopPropagation();
        dragDepth.current += 1;
        setOver(e.dataTransfer.types.includes("Files"));
      }}
      onDragOver={(e) => {
        // Cancel native drag handling so the browser accepts files dropped here.
        e.preventDefault();
        e.stopPropagation();
        e.dataTransfer.dropEffect = "copy";
      }}
      onDragLeave={(e) => {
        e.preventDefault();
        e.stopPropagation();
        dragDepth.current = Math.max(0, dragDepth.current - 1);
        if (!dragDepth.current) setOver(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        e.stopPropagation();
        dragDepth.current = 0;
        setOver(false);
        if (e.dataTransfer.files?.length) onFiles(e.dataTransfer.files);
      }}
    >
      {children}
    </div>
  )
}
