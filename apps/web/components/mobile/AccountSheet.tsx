"use client";
import { phoneLogin } from "@/components/mobile/PhoneSignIn";

import { recoveryCopy } from "@/app/i18n/recovery";
import { AppSheet } from "@/components/mobile/AppSheet";
import { useBabelingApp } from "@/app/hooks/useBabelingApp";
import { useState, type ReactNode } from "react";
import Link from "next/link";
import { useClerk, useUser } from "@clerk/nextjs";
import { ChevronRight, LogIn, LogOut, Moon, Settings2, Sun, UserRound } from "lucide-react";
import { Dialog, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { useThemeToggle } from "@/components/ThemeToggle";
import { useMessages } from "@/app/hooks/useMessages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { toUiLang } from "@/app/i18n/messages";
import s from "./Mobile.module.css";

const logout = { pt: "Sair", ar: "تسجيل الخروج", en: "Sign out", de: "Abmelden", es: "Cerrar sesión", it: "Esci", fr: "Se déconnecter" };

export function HeaderActions({ children }: { children?: ReactNode }) {
  if (!useBabelingApp()) return children;
  return <div className={s.actions}>{children}<AccountSheet /></div>;
}

function AccountSheet() {
  const [open, setOpen] = useState(false);
  const { user } = useUser();
  const [signOut, setSignOut] = useState<"idle" | "busy" | "failed">("idle");
  const clerk = useClerk();
  const { uiLang } = useUserPreferences();
  const m = useMessages();
  const { label, isDark, toggle } = useThemeToggle();
  const name = user?.fullName || user?.primaryEmailAddress?.emailAddress;
  const ThemeIcon = isDark ? Sun : Moon;
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger className={s.profile} aria-label={m.nav.preferences}>
      <span>{name ? name.slice(0, 1).toUpperCase() : <UserRound size={20} strokeWidth={1.8} />}</span>
    </DialogTrigger>
    <AppSheet className={s.sheet} aria-describedby={undefined} onOpenAutoFocus={e => e.preventDefault()}>
      <DialogTitle className={s.sheetTitle}>{m.nav.preferences}</DialogTitle>
      {user ? <>
        <button onClick={() => { setOpen(false); clerk.openUserProfile(); }}>
          <UserRound/><span>{name || "Babeling"}</span><ChevronRight className="rtl:scale-x-[-1]"/>
        </button>
        <Link href="/preferences" onClick={() => setOpen(false)}>
          <Settings2/><span>{m.preferences.readingSettings}</span><ChevronRight className="rtl:scale-x-[-1]"/>
        </Link>
      </> : <button onClick={() => {
        setOpen(false);
        if (phoneLogin(clerk, "/library")) return;
      clerk.openSignIn({ forceRedirectUrl: "/library", signUpForceRedirectUrl: "/reading-setup" });
      }}><LogIn/><span>{m.nav.signIn}</span><ChevronRight className="rtl:scale-x-[-1]"/></button>}
      <button onClick={toggle} data-feedback>
        <ThemeIcon/><span>{label}</span>
      </button>
      {user && signOut === "failed" && <p role="alert">{recoveryCopy(uiLang).logout}</p>}
      {user && <button disabled={signOut === "busy"} onClick={async () => {
        setSignOut("busy");
        try {
          await clerk.signOut({ redirectUrl: "/browse" });
          setSignOut("idle");
        } catch {
          setSignOut("failed");
        }
      }}>
        <LogOut/><span>{logout[toUiLang(uiLang)]}</span>
      </button>}
    </AppSheet>
  </Dialog>;
}
