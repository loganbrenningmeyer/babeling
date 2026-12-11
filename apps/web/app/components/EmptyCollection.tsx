import Link from "next/link";
import { ArrowRight } from "lucide-react";

export function EmptyCollection({ message, href, action }: {
  message: string;
  href: string;
  action: string;
}) {
  return (
    <div className="space-y-5 border-y border-border-strong py-6 sm:py-8">
      <p className="max-w-[46ch] text-pretty font-sans text-xl leading-snug text-foreground sm:text-2xl">
        {message}
      </p>
      <Link href={href} className="inline-flex min-h-10 items-center gap-2 border border-current px-3.5 font-mono text-sm font-medium text-[var(--index-blue)] underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2">
        {action}
        <ArrowRight aria-hidden="true" className="size-4 rtl:rotate-180" />
      </Link>
    </div>
  );
}
