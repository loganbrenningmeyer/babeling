import { arSA } from "@clerk/localizations";

// Say what signing in unlocks. Many readers arriving here have no account yet.
export function clerkLocalization(arabic: boolean) {
  const subtitle = arabic
    ? "سجّل الدخول للحصول على الشروح وحفظ الكلمات ومتابعة القراءة."
    : "Sign in to get explanations, save words and keep your place.";
  const base: typeof arSA = arabic ? arSA : { locale: "en-US" };
  return {
    ...base,
    signIn: { ...base.signIn, start: { ...base.signIn?.start, subtitle, subtitleCombined: subtitle } },
  };
}
