export function VocabularySkeleton({ label, gridClassName }: { label: string; gridClassName: string }) {
  return (
    <div role="status">
      <span className="sr-only">{label}</span>
      <div aria-hidden="true" className="motion-safe:animate-pulse">
        <div className="my-4 h-9 w-64 max-w-full bg-muted" />
        <div className={gridClassName}>
          {["block", "hidden md:block", "hidden xl:block"].map(display => (
            <div key={display} className={`${display} h-40 bg-muted md:h-32`} />
          ))}
        </div>
      </div>
    </div>
  );
}
