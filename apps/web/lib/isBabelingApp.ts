// Presentation hint only. All app routes use the same authentication as the web.
export function isBabelingApp(headers: Headers) {
  return /\bBabelingApp\/\d+/.test(headers.get("user-agent") ?? "");
}
