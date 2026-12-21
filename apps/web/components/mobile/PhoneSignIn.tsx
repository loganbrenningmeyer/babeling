"use client";
import { SignInButton, useClerk } from "@clerk/nextjs";
import { cloneElement, type ReactElement } from "react";
import { useBabelingApp } from "@/app/hooks/useBabelingApp";

type Clerk = ReturnType<typeof useClerk>;
type Bridge = {webkit?: {messageHandlers?: {babeling?: {postMessage(value: string): void}}}};
let pending = false;
const hex = (bytes: Uint8Array) => Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");

export function phoneLogin(clerk: Clerk, destination: string) {
  const bridge = (window as Window & Bridge).webkit?.messageHandlers?.babeling;
  if (!bridge || location.origin !== "https://www.babeling.app" || !navigator.userAgent.includes("BabelingApp/2")) return false;
  if (pending) return true;
  pending = true;
  const failed = () => { pending = false; window.alert("Couldn’t sign in. Please try again."); };
  const verifier = hex(crypto.getRandomValues(new Uint8Array(32)));
  void crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)).then(hash => {
    window.addEventListener("babeling-login", async event => {
      try {
        const code = (event as CustomEvent).detail;
        if (code === "cancel") return;
        const response = await fetch("/api/iphone-login", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code, verifier }),
        });
        if (!response.ok || !clerk.client) throw Error();
        const { ticket } = await response.json();
        const attempt = await clerk.client.signIn.create({ strategy: "ticket", ticket });
        if (attempt.status !== "complete" || !attempt.createdSessionId) throw Error();
        await clerk.setActive({ session: attempt.createdSessionId });
        const url = new URL(destination, location.origin);
        location.replace(url.origin === location.origin ? url.href : "/library");
      } catch { failed(); }
      finally { pending = false; }
    }, { once: true });
    bridge.postMessage("login:" + hex(new Uint8Array(hash)));
  }).catch(failed);
  return true;
}

export function MobileSignInButton({ children, ...props }: {
  children: ReactElement<{onClick?: () => void}>;
  mode: "modal"; forceRedirectUrl: string; signUpForceRedirectUrl: string;
}) {
  const clerk = useClerk();
  if (!useBabelingApp()) return <SignInButton {...props}>{children}</SignInButton>;
  return cloneElement(children, { onClick: () => {
    if (!phoneLogin(clerk, props.forceRedirectUrl)) clerk.openSignIn(props);
  } });
}
