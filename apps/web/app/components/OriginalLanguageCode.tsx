import { getLangColors } from "@/lib/langs";

export function OriginalLanguageCode({ code, label }: { code: string; label: string }) {
  return (
    <span className="whitespace-nowrap" title={label}>
      <span data-language-code="" aria-hidden="true" className={`font-folio text-[11px] ${getLangColors(code)?.text ?? ""}`}>{code.toUpperCase()}</span>
      <span className="sr-only">{label}</span>
    </span>
  );
}
