// Older examples can contain the selection tags from the annotation request.
export function formatAnnotationExample(text: string): string {
  return text
    .replace(/\*\*(<(SOURCE|TARGET)>[\s\S]*?<\/\2>)\*\*/gi, "$1")
    .replace(/<(SOURCE|TARGET)>([\s\S]*?)<\/\1>/gi, (_, _tag, content: string) => {
      const phrase = content.trim().replace(/^\*\*([\s\S]*?)\*\*$/, "$1");
      return `**${phrase}**`;
    })
    .replace(/<\/?(?:SOURCE|TARGET)>/gi, "")
    .replace(/\*\*(\s*)([^*]*?\S)(\s*)\*\*/g, "$1**$2**$3");
}
