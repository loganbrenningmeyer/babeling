import { clerkMiddleware, createRouteMatcher } from "@clerk/nextjs/server";
import { NextResponse } from "next/server";

const isProtectedRoute = createRouteMatcher([
  "/reading-setup",
  "/library(.*)",
  "/vocabulary",
  "/preferences(.*)",
  "/documents(.*)",
]);

export default clerkMiddleware(async (auth, req) => {
  if (isProtectedRoute(req)) {
    const { userId } = await auth();

    if (!userId) {
      // Send the full destination to the sign-up modal so it can resume the request.
      const redirectUrl = new URL("/", process.env.BABELING_LOCAL_PROD_AUTH === "1"
        ? "https://local.babeling.app" : req.url);
      const requestedPath = `${req.nextUrl.pathname}${req.nextUrl.search}`;

      redirectUrl.searchParams.set("auth", "sign-up");
      redirectUrl.searchParams.set("redirect_to", requestedPath);
      redirectUrl.searchParams.set("auth_request", crypto.randomUUID());

      return NextResponse.redirect(redirectUrl);
    }
  }
});

export const config = {
  // The public demo upload can go straight to its route without buffering in Clerk middleware.
  matcher: ["/((?!api/pdf-demo/?$|_next|.*\\..*).*)"],
};
