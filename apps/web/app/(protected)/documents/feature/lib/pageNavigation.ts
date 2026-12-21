// The same directions apply to page turns, sentence reveal and shortcut hints.
export function pageNavigation(uiLang: string) {
  const rtl = uiLang === "ar";
  return {
    rtl,
    prevKey: rtl ? "ArrowRight" : "ArrowLeft",
    nextKey: rtl ? "ArrowLeft" : "ArrowRight",
    prevArrow: rtl ? "→" : "←",
    nextArrow: rtl ? "←" : "→",
  };
}

export function pageInput(value: string) {
  const digits = value.trim().replace(/[٠-٩۰-۹]/gu, digit => String(digit.charCodeAt(0) & 15));
  return /^\d+$/.test(digits) ? Number(digits) : NaN;
}
