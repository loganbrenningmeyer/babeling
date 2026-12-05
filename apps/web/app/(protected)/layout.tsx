import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";

import { AppUserProvider } from "@/components/AppUserProvider";

export default async function ProtectedLayout({ children }: { children: React.ReactNode }) {
  const { userId } = await auth();

  if (!userId) {
    redirect("/?auth=sign-up&redirect_to=/browse&auth_request=protected-layout");
  }

  // Bridge the authenticated Clerk session to the app's database user for these routes.
  return <AppUserProvider>{children}</AppUserProvider>;
}
