import { auth, clerkClient } from "@clerk/nextjs/server";
import { createHash, hkdfSync } from "node:crypto";
import { EncryptJWT, jwtDecrypt } from "jose";

const origin = "https://www.babeling.app";
const valid = (s: unknown): s is string => typeof s === "string" && /^[a-f0-9]{64}$/.test(s);
const options = { headers: { "Cache-Control": "private, no-store" } };

// Only the initiating web view has the verifier. The system browser receives
// its hash and returns an encrypted envelope containing a one-use Clerk ticket.
export async function POST(request: Request) {
  const deny = () => new Response(null, { status: 403, ...options });
  if (request.headers.get("origin") !== origin || new URL(request.url).origin !== origin ||
      request.headers.get("content-type") !== "application/json") return deny();
  const secret = process.env.CLERK_SECRET_KEY;
  if (!secret || !secret.startsWith("sk_live_")) return deny();
  const key = new Uint8Array(hkdfSync("sha256", secret, "", "babeling-ios-ticket-v1", 32));
  try {
    const body = await request.json();
    if (valid(body.verifier) && typeof body.code === "string" && body.code.length < 8192) {
      const challenge = createHash("sha256").update(body.verifier).digest("hex");
      const { payload } = await jwtDecrypt(body.code, key, {
        audience: challenge, issuer: origin, requiredClaims: ["exp"],
        keyManagementAlgorithms: ["dir"], contentEncryptionAlgorithms: ["A256GCM"],
      });
      return Response.json({ ticket: payload.ticket }, options);
    }
    if (!valid(body.challenge)) return deny();
    const { userId } = await auth();
    if (!userId) return deny();
    const client = await clerkClient();
    const { token } = await client.signInTokens.createSignInToken({ userId, expiresInSeconds: 60 });
    const code = await new EncryptJWT({ ticket: token })
      .setProtectedHeader({ alg: "dir", enc: "A256GCM" })
      .setAudience(body.challenge).setIssuer(origin).setExpirationTime("60s").encrypt(key);
    return Response.json({ code }, options);
  } catch {
    return deny();
  }
}
