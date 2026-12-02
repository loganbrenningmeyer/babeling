import { cn } from "@/lib/utils";

// Read-only text surface sets line height while the caller chooses wrapping / truncation.
export function TextSurface({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        `
        leading-6
        `,
        className
      )}
    >
      {children}
    </div>
  );
}
