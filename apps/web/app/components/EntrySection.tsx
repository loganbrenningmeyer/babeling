import type { ReactNode } from "react";
import scopeStyles from "@/components/ScopeControl/ScopeControl.module.css";
import { cn } from "@/lib/utils";

export function EntrySection({ title, children, action, className }: {
  title: string;
  children: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("min-w-0 border border-border", className)}>
      <div className={`${scopeStyles.headingTint} flex items-center justify-between border-b border-border-strong`}>
        <h3 className="type-ui-label">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}
