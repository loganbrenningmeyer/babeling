import { cn } from "@/lib/utils";

// Shared surface for the upload drop area and editable text.
export function AppSurface({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        `
        w-full
        rounded-md
        bg-background
        shadow
        `,
        className
      )}
      {...props}
    />
  );
}
