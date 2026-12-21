"use client";

import { createContext, useContext } from "react";

// Set from the native container's user agent during SSR, before layout or hydration.
const BabelingAppContext = createContext(false);

export function useBabelingApp() {
  return useContext(BabelingAppContext);
}

export function BabelingAppProvider({ value, children }: { value: boolean; children: React.ReactNode }) {
  return <BabelingAppContext.Provider value={value}>{children}</BabelingAppContext.Provider>;
}
