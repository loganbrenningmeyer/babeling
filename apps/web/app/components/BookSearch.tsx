import { Search } from "lucide-react";
import { Input } from "@/components/ui/input";

export function BookSearch({ query, onChange, label }: {
  query: string;
  onChange: (query: string) => void;
  label: string;
}) {
  return (
    <div className="relative min-w-0 flex-1 basis-48 sm:max-w-72">
      <Search aria-hidden="true" className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
      <Input value={query} onChange={event => onChange(event.target.value)}
        aria-label={label} placeholder={label}
        className="rounded-none border-border bg-card pl-9" />
    </div>
  );
}
