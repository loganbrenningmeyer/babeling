"use client";

import Image from "next/image";
import { useId, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import type { UploadMessages } from "@/app/i18n/messages";
import { useUploadPreview } from "@/app/hooks/useUploadPreview";
import { cn } from "@/lib/utils";
import { Dropzone } from "./Dropzone";

const extensions = ["txt", "epub", "pdf"];
const actionClass = "h-9 cursor-pointer rounded-none px-0 font-sans text-sm text-index-blue underline-offset-4 focus-visible:outline-2 focus-visible:outline-index-blue focus-visible:ring-0";

function fileSize(bytes: number) {
  const unit = bytes >= 1_000_000 ? "megabyte" : bytes >= 1000 ? "kilobyte" : "byte";
  const divisor = { byte: 1, kilobyte: 1000, megabyte: 1_000_000 }[unit];
  return new Intl.NumberFormat(document.documentElement.lang || undefined, {
    style: "unit",
    unit,
    maximumFractionDigits: 1,
  }).format(bytes / divisor);
}

export function UploadSurface({ file, onFileChange, labels, previewPdf }: {
  file: File | null;
  onFileChange: (file: File | null) => void;
  labels: UploadMessages["uploadFile"];
  previewPdf: boolean;
}) {
  const { title, coverUrl } = useUploadPreview(file, previewPdf);
  const inputRef = useRef<HTMLInputElement>(null);
  const chooseRef = useRef<HTMLButtonElement>(null);
  const metadataId = useId();
  const [invalid, setInvalid] = useState(false);
  const [failedCover, setFailedCover] = useState<string>();
  const cover = coverUrl === failedCover ? undefined : coverUrl;

  function selectFile(candidate?: File) {
    if (!candidate) return;
    const valid = extensions.some(ext => candidate.name.toLowerCase().endsWith(`.${ext}`));
    setInvalid(!valid);
    if (valid) onFileChange(candidate);
  }

  return (
    <Dropzone
      onFiles={files => selectFile(files[0])}
      className="relative flex min-h-full min-w-0 items-center justify-center gap-3 border-2 border-dotted border-foreground/35 bg-background px-3 py-2 font-sans sm:gap-4"
    >
      <input
        hidden
        type="file"
        ref={inputRef}
        accept={extensions.map(ext => `.${ext}`).join(",")}
        onChange={event => {
          selectFile(event.currentTarget.files?.[0]);
          event.currentTarget.value = "";
        }}
      />
      {cover && (
        <Image
          key={cover}
          src={cover}
          alt=""
          unoptimized
          width={88}
          height={112}
          className="h-auto max-h-24 w-auto max-w-20 shrink-0 object-contain sm:max-h-28 sm:max-w-28"
          onError={() => setFailedCover(cover)}
        />
      )}
      <div className={cn("flex min-w-0 flex-col gap-1", !cover && "text-center")}>
        {file && (
          <div aria-live="polite">
            <p className="line-clamp-2 [overflow-wrap:anywhere] text-base font-semibold leading-tight" title={title}>{title}</p>
            <p id={metadataId} className="mt-1 font-mono text-xs text-muted-foreground">
              {file.name.split(".").pop()?.toUpperCase()} · {fileSize(file.size)}
            </p>
          </div>
        )}
        <div className={cn("flex flex-wrap items-baseline", !cover && "justify-center", file ? "gap-x-4" : "gap-x-1.5")}>
          <Button
            ref={chooseRef}
            type="button"
            variant="link"
            aria-describedby={metadataId}
            className={actionClass + " after:absolute after:inset-0" + (file ? "" : " underline")}
            onClick={() => inputRef.current?.click()}
          >
            {file ? labels.change : labels.choose}
          </Button>
          {file ? (
            <Button
              type="button"
              variant="link"
              className={actionClass + " relative"}
              onClick={() => {
                onFileChange(null);
                setInvalid(false);
                chooseRef.current?.focus();
              }}
            >
              {labels.remove}
            </Button>
          ) : (
            <span className="text-sm text-muted-foreground">{labels.dropHint}</span>
          )}
        </div>
        {!file && (
          <p id={metadataId} className="font-mono text-[11px] font-semibold tracking-[0.055em] text-muted-foreground">
            {extensions.join(" · ").toUpperCase()}
          </p>
        )}
        {invalid && <p role="alert" className="text-sm text-destructive">{labels.unsupported}</p>}
      </div>
    </Dropzone>
  );
}
