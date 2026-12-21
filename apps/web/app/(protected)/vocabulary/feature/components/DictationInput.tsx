import { useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

// Keep the same keys across all prompts in a language.
const variants: Record<string, Record<string, string>> = {
  fr: { a: "àâæ", e: "éèêë", i: "îï", o: "ôœ", u: "ùûü", y: "ÿ", c: "ç" },
  pt: { a: "áàâã", e: "éê", i: "í", o: "óôõ", u: "úü", c: "ç" },
  es: { a: "á", e: "é", i: "í", o: "ó", u: "úü", n: "ñ" },
  it: { a: "à", e: "èé", i: "ì", o: "òó", u: "ù" },
  de: { a: "ä", o: "ö", u: "ü", s: "ß" },
  ar: { ا: "أإآٱ", و: "ؤ", ي: "ىئ", ه: "ة", ء: "ء" },
};

const keyStyle = "relative inline-flex h-11 min-w-9 cursor-pointer items-center justify-center gap-0.5 rounded-none border border-border bg-subtle px-1 font-serif text-lg hover:bg-index-blue/10 focus-visible:outline-index-blue data-[state=open]:border-index-blue data-[state=open]:text-index-blue";

export function DictationInput({ language, label, value, onChange }: {
  language: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState<string | null>(null);
  const groups = variants[language];

  function insert(letter: string) {
    const field = input.current;
    if (!field) return;
    field.setRangeText(letter, field.selectionStart ?? value.length, field.selectionEnd ?? value.length, "end");
    onChange(field.value);
    setOpen(null);
    field.focus({ preventScroll: true });
  }

  function letterButton(letter: string) {
    return <button type="button" key={letter} className={keyStyle}
      onPointerDown={event => event.preventDefault()} onClick={() => insert(letter)}>{letter}</button>;
  }

  return <div dir={language === "ar" ? "rtl" : "ltr"}>
    <input ref={input} type="text" lang={language} aria-label={label} placeholder={label}
      autoComplete="off" autoCorrect="off" autoCapitalize="none" spellCheck={false} enterKeyHint="done"
      value={value} onChange={event => { setOpen(null); onChange(event.target.value); }}
      className="w-full border border-border-strong bg-background px-3 py-3 font-serif text-xl placeholder:text-base placeholder:text-muted-foreground focus-visible:outline-2 focus-visible:outline-index-blue" />
    {groups && <div lang={language} className="flex flex-wrap gap-1.5 pt-2 [&>button]:pb-3">
      {Object.entries(groups).map(([base, forms]) => forms.length === 1 ? letterButton(forms) : (
        <Popover key={base} open={open === base} onOpenChange={show => setOpen(show ? base : null)}>
          <PopoverTrigger type="button" className={keyStyle} onPointerDown={event => event.preventDefault()}>
            {base}
            <span aria-hidden className="absolute inset-x-1 bottom-0 flex h-3 justify-center border-t border-current/15">
              <ChevronDown className="size-3" />
            </span>
          </PopoverTrigger>
          <PopoverContent lang={language} aria-label={base} className="flex w-auto gap-1 rounded-none p-1" collisionPadding={8}
            onOpenAutoFocus={event => { if (document.activeElement === input.current) event.preventDefault(); }}
            onCloseAutoFocus={event => { if (document.activeElement === input.current) event.preventDefault(); }}>
            {Array.from(forms, letterButton)}
          </PopoverContent>
        </Popover>
      ))}
    </div>}
  </div>;
}
