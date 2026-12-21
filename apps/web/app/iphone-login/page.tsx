"use client";

import { SignIn, useUser } from "@clerk/nextjs";
import { useState } from "react";
import { useSearchParams } from "next/navigation";

export default function PhoneLogin() {
  const challenge = useSearchParams().get("challenge");
  const { user, isLoaded } = useUser();
  const [status, setStatus] = useState("idle");
  if (!challenge || !/^[a-f0-9]{64}$/.test(challenge)) return <p>Restart sign-in from Babeling.</p>;
  const path = "/iphone-login?challenge=" + challenge;
  async function approve() {
    setStatus("busy");
    try {
      const response = await fetch("/api/iphone-login", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ challenge }),
      });
      if (!response.ok) throw Error();
      const { code } = await response.json();
      window.location.replace("com.babeling.reader.dev://finish/" + challenge + "#" + code);
    } catch { setStatus("failed"); }
  }
  return <section className="mx-auto flex max-w-md flex-col items-center gap-5 p-6 text-center">
    <h1 className="text-2xl">Sign in to Babeling on iPhone</h1>
    {isLoaded && (!user
      ? <SignIn routing="hash" forceRedirectUrl={path} signUpForceRedirectUrl={path} />
      : <>
        <p>{user.primaryEmailAddress?.emailAddress}</p>
        <p>Continue only if you started this sign-in in the Babeling app on this iPhone.</p>
        <button className="rounded-full bg-blue-700 px-6 py-3 text-white" disabled={status === "busy"} onClick={approve}>Continue in Babeling</button>
        {status === "failed" && <p role="alert">Couldn’t finish signing in. Please try again.</p>}
      </>)}
  </section>;
}
