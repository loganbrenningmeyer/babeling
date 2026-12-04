import { useEffect, useState, useSyncExternalStore } from "react";

export const pageStyles = ["softWhite", "paper", "dark"] as const;
export type ReaderPageStyle = typeof pageStyles[number];
export type ReaderPageStylePreference = ReaderPageStyle | "followApp";
const storageKey = "babeling.readerPageStyle";

function subscribeTheme(update: () => void) {
  const observer = new MutationObserver(update);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => observer.disconnect();
}

export function useReaderPageStyle() {
  const dark = useSyncExternalStore(subscribeTheme,
    () => document.documentElement.classList.contains("dark"), () => false);
  const [preference, setPreference] = useState<ReaderPageStylePreference>("followApp");
  useEffect(() => {
    try {
      const saved = localStorage.getItem(storageKey);
      setPreference(pageStyles.find(style => style === saved) ?? "followApp");
    } catch { /* Keep the theme-based default. */ }
  }, []);

  function choosePageStyle(style: ReaderPageStylePreference) {
    setPreference(style);
    try { localStorage.setItem(storageKey, style); } catch { /* Use the selection for this session. */ }
  }

  const pageStyle = preference === "followApp" ? (dark ? "dark" : "softWhite") : preference;
  return { pageStyle, preference, choosePageStyle };
}
