"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@clerk/nextjs";
import { BookMarked, ChevronLeft, LibraryBig, Search } from "lucide-react";
import { useEffect, useLayoutEffect, useOptimistic, useRef, useTransition, type CSSProperties } from "react";
import { useMessages } from "@/app/hooks/useMessages";
import s from "./Mobile.module.css";

function sendNative(action: "select" | "dark" | "paper" | "white") {
  const host = window as Window & {
    webkit?: { messageHandlers?: { babeling?: { postMessage: (message: string) => void } } };
  };
  host.webkit?.messageHandlers?.babeling?.postMessage(action);
}

function useSystemControls(path: string) {
  useLayoutEffect(() => {
    const root = document.documentElement;
    const update = () => {
      const page = document.querySelector("[data-document-reader] [data-page-style]")?.getAttribute("data-page-style");
      if (page === "softWhite") sendNative("white");
      else if (page === "paper" || page === "dark") sendNative(page);
      else sendNative(root.classList.contains("dark") ? "dark" : "paper");
    };
    update();
    const observer = new MutationObserver(update);
    observer.observe(root, { attributes: true, attributeFilter: ["class"] });
    observer.observe(document.body, { attributes: true, attributeFilter: ["data-page-style"], subtree: true });
    return () => observer.disconnect();
  }, [path]);

  useEffect(() => {
    const feedback = (event: MouseEvent) => {
      if (event.isTrusted && event.target instanceof Element &&
          event.target.closest("nav a,button[aria-pressed],button[aria-haspopup],button[data-feedback]")) sendNative("select");
    };
    document.addEventListener("click", feedback, true);
    return () => document.removeEventListener("click", feedback, true);
  }, []);
}

// Preserve separate positions for each tab, including lists filled asynchronously.
function useTabHistory(path: string, isTab: boolean, fallback: string) {
  const router = useRouter();
  const positions = useRef(new Map<string, number>());
  const previousTab = useRef("");
  useLayoutEffect(() => {
    if (!isTab) {
      const back = () => {
        if (previousTab.current) router.back();
        else router.replace(fallback);
      };
      window.addEventListener("babeling:back", back);
      return () => window.removeEventListener("babeling:back", back);
    }
    previousTab.current = path;
    const y = positions.current.get(path) ?? 0;
    const remember = () => positions.current.set(path, window.scrollY);
    const observer = new ResizeObserver(restore);
    function stop() {
      observer.disconnect();
      window.removeEventListener("touchstart", stop);
      window.addEventListener("scroll", remember);
    }
    function restore() {
      window.scrollTo(0, y);
      if (Math.abs(window.scrollY - y) < 2) stop();
    }
    observer.observe(document.body);
    window.addEventListener("touchstart", stop, { passive: true });
    restore();
    const timeout = window.setTimeout(stop, 1800);
    return () => {
      clearTimeout(timeout);
      stop();
      window.removeEventListener("scroll", remember);
    };
  }, [path, isTab, fallback, router]);
}

export function MobileNavigation({ signedIn }: { signedIn: boolean }) {
  const m = useMessages();
  const path = usePathname();
  const router = useRouter();
  const { isSignedIn = signedIn } = useAuth();
  const [pending, navigate] = useTransition();
  const tabs = [
    { label: m.nav.library, href: isSignedIn ? "/library" : "/guest/library", Icon: LibraryBig },
    { label: m.nav.browse, href: "/browse", Icon: Search },
    { label: m.library.glossary, href: isSignedIn ? "/vocabulary" : "/guest/vocabulary", Icon: BookMarked },
  ];
  const active = tabs.findIndex(tab => tab.href === path);
  const [selected, selectTab] = useOptimistic(active);
  useSystemControls(path);
  useTabHistory(path, active >= 0, isSignedIn ? "/library" : "/browse");

  if (path.startsWith("/read/") || path.startsWith("/documents/")) return null;
  if (active < 0) return (
    <header className={s.subnav}>
      <button data-feedback onClick={() => window.dispatchEvent(new Event("babeling:back"))}>
        <ChevronLeft className="rtl:scale-x-[-1]" size={20}/>{m.library.back}
      </button>
    </header>
  );

  return (
    <nav aria-label="Babeling" className={s.dock} data-app-tabs="" aria-busy={pending}
      style={{ "--tab": selected } as CSSProperties}>
      {tabs.map(({ label, href, Icon }, index) => (
        <Link key={href} href={href} replace scroll={false} aria-current={index === selected ? "page" : undefined}
          onNavigate={event => {
            event.preventDefault();
            if (index === active && !pending) {
              window.scrollTo({ top: 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
            } else {
              navigate(() => {
                selectTab(index);
                router.replace(href, { scroll: false });
              });
            }
          }}>
          <Icon aria-hidden size={23} strokeWidth={index === selected ? 2.25 : 1.75} />
          <span>{label}</span>
        </Link>
      ))}
    </nav>
  );
}
