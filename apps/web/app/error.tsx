"use client";

import { Recovery } from "@/components/Recovery";

export default function ErrorPage() {
  // Reset alone replays the failed Server Component payload.
  return <Recovery reason="crash" />;
}
