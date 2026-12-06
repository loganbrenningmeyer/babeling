import type { ReactNode } from "react";
import scopeStyles from "@/components/ScopeControl/ScopeControl.module.css";

export function EntrySection({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="min-w-0 border border-border">
      <div className={`${scopeStyles.headingTint} flex items-center justify-between border-b border-border-strong`}>
        <h3 className="font-folio text-[11px] font-semibold">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}
