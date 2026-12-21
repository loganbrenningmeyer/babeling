import { timedFetch } from "../../../../../lib/timedFetch";
import { validateAlignment } from "./validateAlignment";
import type { AlignmentPayload } from "../types/pageTranslation";
import type { AlignResponseDTO } from "../types/align";
import type { TranslateParagraph } from "../types/translate";

import { toParagraphsDTO } from "../types/align";

/**************************
 * `align()`
 * -- Send the translated sentence pairs for word alignment
 * -- Return the token streams / links used by the reader and saved translations
 **************************/
export async function align(args: {
  paragraphs: TranslateParagraph[];
  srcLang: string;
  tgtLang: string;
}): Promise<AlignmentPayload> {
  const res = await timedFetch("/api/align", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      paragraphs: toParagraphsDTO(args.paragraphs),
      src_lang: args.srcLang,
      tgt_lang: args.tgtLang,
    }),
  }, 190000);

  if (!res.ok) {
    throw new Error("Align failed");
  }

  return validateAlignment((await res.json()) as AlignResponseDTO);
}
