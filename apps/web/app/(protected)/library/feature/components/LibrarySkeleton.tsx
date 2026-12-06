import { useMessages } from "@/app/hooks/useMessages";
import readingGrid from "@/app/components/ReadingGrid.module.css";

export function LibrarySkeleton() {
  const m = useMessages().library;
  return (
    <div role="status">
      <span className="sr-only">{m.loading}</span>
      <div aria-hidden="true" className="motion-safe:animate-pulse">
        <div className="my-4 h-9 w-64 max-w-full bg-muted" />
        <div className={readingGrid.grid}>
          {[0, 1, 2, 3, 4, 5].map(tile => (
            <div key={tile}>
              <div className="aspect-[2/3] bg-muted" />
              <div className="mt-2.5 h-4 w-3/4 bg-muted" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
