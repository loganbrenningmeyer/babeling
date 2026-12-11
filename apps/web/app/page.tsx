import { auth } from "@clerk/nextjs/server";

import { AuthModalLauncher } from "@/app/components/AuthModalLauncher";
import { Homepage } from "./home/Homepage";

export const metadata = {
  title: "Home",
  description: "Read books in another language with side-by-side translations, word explanations and pronunciation.",
};

export default async function Home({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ userId }, sp] = await Promise.all([auth(), searchParams]);
  const target = typeof sp.redirect_to === "string" && /^\/(?![/\\])/.test(sp.redirect_to)
    ? sp.redirect_to : "/browse";
  return (
    <>
      {!userId && sp.auth === "sign-up" && (
        <AuthModalLauncher key={typeof sp.auth_request === "string" ? sp.auth_request : target} forceRedirectUrl={target} />
      )}
      <Homepage signedIn={!!userId} />
    </>
  );
}
