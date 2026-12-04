export type BlockStyle = {
  wrapperClassName: string;
  textClassName: string;
};

// Match imported block tags across both panes / use paragraph spacing for unknown tags.
export function getBlockStyle(tag: string | null): BlockStyle {
  switch (tag) {
    case "h1":
      return {
        wrapperClassName: "pt-4",
        textClassName: "text-[1.5em] font-semibold leading-tight tracking-tight text-foreground",
      };

    case "h2":
      return {
        wrapperClassName: "pt-3",
        textClassName: "text-[1.2em] font-semibold leading-tight tracking-tight text-foreground",
      };

    case "h3":
      return {
        wrapperClassName: "pt-2",
        textClassName: "text-[1em] font-semibold leading-snug text-foreground",
      };

    case "h4":
      return {
        wrapperClassName: "pt-2",
        textClassName: "text-[.9em] font-semibold leading-snug text-foreground",
      };

    case "h5":
      return {
        wrapperClassName: "pt-1",
        textClassName: "text-[.8em] font-semibold leading-snug text-foreground",
      };

    case "h6":
      return {
        wrapperClassName: "pt-1",
        textClassName: "text-[.7em] font-semibold leading-snug text-foreground/90",
      };

    case "blockquote":
      return {
        wrapperClassName: "border-l-2 border-border/80 pl-4",
        textClassName: "italic leading-[1.6] text-foreground/85",
      };

    case "pre":
      return {
        wrapperClassName: "overflow-x-auto rounded-md border border-border/70 bg-muted/30 px-4 py-3",
        textClassName: "font-mono text-[0.95em] leading-[1.47] text-foreground",
      };

    case "li":
      return {
        wrapperClassName: "pl-5",
        textClassName: "leading-[1.65] text-inherit",
      };

    case "div":
    case "p":
    default:
      return {
        wrapperClassName: "",
        textClassName: "leading-[1.65] text-inherit",
      };
  }
}
