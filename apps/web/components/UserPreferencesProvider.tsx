"use client";

import React, {
  createContext,
  useContext,
  useEffect,
  useState,
  useLayoutEffect,
  useRef,
} from "react";
import { useAuth } from "@clerk/nextjs";

import { isUiLang } from "@/app/i18n/locales";
import { isReaderFont, type ReaderFont } from "@/lib/reader-font";

import { isTheme, readPageStyle, readerStyleKey, saveAppearanceCookie, type ReaderPageStylePreference, type ThemePref } from "@/lib/appearance";

type UserPrefsState = {
  uiLang: string;
  browserLang: string;
  srcLang: string | null;
  tgtLang: string | null;
  theme: ThemePref;
  isDark: boolean;
  readerStyle: ReaderPageStylePreference;
  setReaderStyle: (style: ReaderPageStylePreference) => void;

  readerFont: ReaderFont;
  setReaderFont: (next: ReaderFont) => Promise<void>;

  setUiLang: (next: string) => void;
  setSrcLang: (next: string | null) => void;
  setTgtLang: (next: string | null) => void;
  setTheme: (next: ThemePref) => void;

  loading: boolean;
};

const UserPrefsContext = createContext<UserPrefsState | null>(null);

export function UserPreferencesProvider({
  browserLang,
  initialUiLang,
  themeKey,
  hasInitialTheme,
  initialPageStyle,
  initialTheme = "system",
  children,
}: {
  browserLang: string;
  initialUiLang: string;
  themeKey: string;
  hasInitialTheme: boolean;
  initialPageStyle?: ReaderPageStylePreference;
  initialTheme?: ThemePref;
  children: React.ReactNode;
}) {
  const { isSignedIn } = useAuth();
  const [uiLang, setUiLangState] = useState(initialUiLang);
  const [srcLang, setSrcLangState] = useState<string | null>(null);
  const [tgtLang, setTgtLangState] = useState<string | null>(null);
  const [theme, setThemeState] = useState<ThemePref>(initialTheme);
  const [isDark, setIsDark] = useState(initialTheme === "dark");
  const [readerFont, setReaderFontState] = useState<ReaderFont>("lora");
  const [readerStyle, setReaderStyleState] = useState<ReaderPageStylePreference>(initialPageStyle ?? "followApp");
  const themeChosen = useRef(hasInitialTheme);
  const themeSave = useRef(Promise.resolve());
  const languageSave = useRef(Promise.resolve());
  const savedLanguages = useRef<{ src: string | null; tgt: string | null }>({ src: null, tgt: null });

  useLayoutEffect(() => {
    if (initialPageStyle !== undefined) return;
    // Migrate the reader's previous device-local setting.
    try {
      const style = readPageStyle(localStorage.getItem(readerStyleKey));
      setReaderStyleState(style);
      saveAppearanceCookie(readerStyleKey, style);
    } catch { /* Storage can be unavailable. */ }
  }, [initialPageStyle]);

  const [loading, setLoading] = useState(true);

  // -------------------------
  // PATCH helper (fire-and-forget)
  // -------------------------
  type UserPrefsPatch = Partial<{
    preferred_ui_lang: string;
    preferred_src_lang: string | null;
    preferred_tgt_lang: string | null;
    reader_font: ReaderFont;
    theme: ThemePref;
  }>;

  const patchPrefs = (partial: UserPrefsPatch) => {
    if (!isSignedIn) return;
    return fetch("/api/user_preferences", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(partial),
    });
  };

  // -------------------------
  // Initial fetch from DB
  // -------------------------
  useEffect(() => {
    if (!isSignedIn) return;

    // Prevent state updates after unmounting component
    let cancelled = false;

    // -------------------------
    // Fetch user preferences from database
    // -------------------------
    (async () => {
      try {
        const res = await fetch("/api/user_preferences", { cache: "no-store" });
        if (!res.ok) throw new Error("Error fetching user preferences");
        const data = await res.json();

        if (cancelled) return;

        // -------------------------
        // Update states
        // -------------------------
        // Non-nullable in DB (server defaults ensure these exist)
        setUiLangState(isUiLang(data.preferred_ui_lang) ? data.preferred_ui_lang : browserLang);
        if (!themeChosen.current && isTheme(data.theme)) setThemeState(data.theme);
        if (isReaderFont(data.reader_font)) setReaderFontState(data.reader_font);
        // Nullable in DB
        savedLanguages.current = { src: data.preferred_src_lang ?? null, tgt: data.preferred_tgt_lang ?? null };
        setSrcLangState(savedLanguages.current.src);
        setTgtLangState(savedLanguages.current.tgt);
      } catch {
        // keep defaults
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [browserLang, isSignedIn]);

  // -------------------------
  // Set <html lang={uiLang}> for screen reader accessibility
  // -- e.g., using browser speech engine, accent rules, etc.
  // -------------------------
  useEffect(() => {
    document.documentElement.lang = uiLang;
  }, [uiLang]);

  // -------------------------
  // Set light / dark theme
  // -------------------------
  useLayoutEffect(() => {
    const root = document.documentElement;
    const media = window.matchMedia("(prefers-color-scheme: dark)");

    const applyTheme = () => {
      const isDark =
        theme === "system" ? media.matches : theme === "dark";

      root.classList.toggle("dark", isDark);
      setIsDark(isDark);
    };

    applyTheme();

    if (theme !== "system") {
      return;
    }

    media.addEventListener("change", applyTheme);

    return () => {
      media.removeEventListener("change", applyTheme);
    };
  }, [theme]);

  // -------------------------
  // Preference setters
  // -- Optimistic: Updates UI render immediately, then patches backend
  // -------------------------
  const setUiLang = (next: string) => {
    // Update UI lang render immediately
    setUiLangState(next);
    patchPrefs({ preferred_ui_lang: next });
  };

  function saveLanguage(partial: Pick<UserPrefsPatch, "preferred_src_lang" | "preferred_tgt_lang">) {
    if (!isSignedIn) return;

    // Both preferences must stay distinct, so persist changes in interaction order.
    const save = languageSave.current.then(async () => {
      const res = await patchPrefs(partial);
      if (!res?.ok) return;
      const data = await res.json();
      savedLanguages.current = { src: data.preferred_src_lang, tgt: data.preferred_tgt_lang };
    });
    const queued = save.catch(() => {}).then(() => {
      if (languageSave.current !== queued) return;
      setSrcLangState(savedLanguages.current.src);
      setTgtLangState(savedLanguages.current.tgt);
    });
    languageSave.current = queued;
  }

  const setSrcLang = (next: string | null) => {
    // Update src lang in browser immediately
    setSrcLangState(next);
    saveLanguage({ preferred_src_lang: next });
  };

  const setTgtLang = (next: string | null) => {
    // Update tgt lang in browser immediately
    setTgtLangState(next);
    saveLanguage({ preferred_tgt_lang: next });
  };

  const setReaderStyle = (style: ReaderPageStylePreference) => {
    setReaderStyleState(style);
    saveAppearanceCookie(readerStyleKey, style);
  };

  const setTheme = (next: ThemePref) => {
    themeChosen.current = true;
    saveAppearanceCookie(themeKey, next);
    setReaderStyle("followApp");
    setThemeState(next);
    // Keep rapid selections in order when syncing this device to the account.
    themeSave.current = themeSave.current.then(() => patchPrefs({ theme: next })).then(() => {}, () => {});
  };

  // Apply the new reader font after the save succeeds so a failed save keeps the prior choice.
  const setReaderFont = async (next: ReaderFont) => {
    const res = await patchPrefs({ reader_font: next });
    if (!res?.ok) throw new Error("Failed to save reader font");
    setReaderFontState(next);
  };

  const value = {
    browserLang,
    readerFont,
    readerStyle,
    setReaderStyle,
    setReaderFont,
    uiLang,
    srcLang,
    tgtLang,
    theme,
    isDark,
    setUiLang,
    setSrcLang,
    setTgtLang,
    setTheme,
    loading: isSignedIn === undefined || (isSignedIn && loading),
  };

  return (
    <UserPrefsContext.Provider value={value}>
      {children}
    </UserPrefsContext.Provider>
  );
}

// Let the design reference exercise the reader's font controls without saving account preferences.
export function ReaderFontPreviewProvider({ children, uiLang }: { children: React.ReactNode; uiLang?: string }) {
  const preferences = useUserPreferences();
  const [readerFont, setFont] = useState<ReaderFont>("lora");
  return (
    <UserPrefsContext.Provider value={{ ...preferences, uiLang: uiLang ?? preferences.uiLang, readerFont, loading: false, setReaderFont: async font => setFont(font) }}>
      {children}
    </UserPrefsContext.Provider>
  );
}

export function useUserPreferences() {
  const ctx = useContext(UserPrefsContext);
  if (!ctx)
    throw new Error(
      "useUserPreferences must be used within UserPreferencesProvider"
    );
  return ctx;
}
