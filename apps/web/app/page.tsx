import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { isBabelingApp } from "@/lib/isBabelingApp";
import { getServerMessages } from "./i18n/serverMessages";
import { auth } from "@clerk/nextjs/server";

import { AuthModalLauncher } from "@/app/components/AuthModalLauncher";
import { Homepage } from "./home/Homepage";

export async function generateMetadata() {
  const m = await getServerMessages();
  return { title: m.nav.home, description: m.home.description };
}

export default async function Home({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ userId }, sp] = await Promise.all([auth(), searchParams]);
  const target = typeof sp.redirect_to === "string" && /^\/(?![/\\])/.test(sp.redirect_to)
    ? sp.redirect_to : "/browse";
  if (isBabelingApp(await headers())) {
    if (!userId && sp.auth === "sign-up") redirect("/browse?auth=sign-up&redirect_to=" + encodeURIComponent(target));
    redirect(userId ? "/library" : "/browse");
  }
  return (
    <>
      {!userId && sp.auth === "sign-up" && (
        <AuthModalLauncher key={typeof sp.auth_request === "string" ? sp.auth_request : target} forceRedirectUrl={target} />
      )}
      <Homepage signedIn={!!userId} />
    </>
  );
}
