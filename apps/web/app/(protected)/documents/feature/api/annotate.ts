import { timedFetch } from "../../../../../lib/timedFetch";
import type { 
  AnnotateResponse, 
  AnnotateResponseDTO,
  AnnotateDefinitionDataDTO,
  AnnotateDomainData,
  AnnotateDomainDataDTO,
  AnnotateRequestDTO,
  AnnotateArgs,
} from "../types/annotate";

// -------------------------
// Helper to map frontend domain data -> backend domain data
// -------------------------
function toDomainDTO(d: AnnotateDomainData): AnnotateDomainDataDTO {
  return {
    words: d.words,
    spaces: d.spaces,
    sent_ids: d.sentIds,
    par_ids: d.parIds,
  };
}

function toDefinition(data: AnnotateDefinitionDataDTO) {
  return {
    form: data.form,
    senseKey: data.sense_key,
    posForm: data.pos_form,
    ipaForm: data.ipa_form,
    learningIndex: data.learning_index,
    learningIpa: data.learning_ipa,
    lemma: data.lemma,
    posLemma: data.pos_lemma,
    ipaLemma: data.ipa_lemma,
    gloss: data.gloss,
    srcSentence: data.src_sentence,
    srcParagraph: data.src_paragraph,
    tgtSentence: data.tgt_sentence,
    tgtParagraph: data.tgt_paragraph,
  };
}

type PreviewHandler = (
  definition: AnnotateResponse["definition"],
  usage?: AnnotateResponse["usage"],
) => void;

async function readCard(response: Response, onPreview: PreviewHandler): Promise<AnnotateResponseDTO> {
  if (!response.body) throw new Error("Missing annotation response");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) throw new Error("Incomplete annotation");
      buffer += value;
      let newline: number;
      while ((newline = buffer.indexOf("\n")) !== -1) {
        const event: AnnotateResponseDTO | { preview: AnnotateDefinitionDataDTO; usage?: AnnotateResponseDTO["usage"] } | { error: string } =
          JSON.parse(buffer.slice(0, newline));
        buffer = buffer.slice(newline + 1);
        if ("error" in event) throw new Error(event.error);
        if ("definition" in event) return event;
        onPreview(toDefinition(event.preview), event.usage);
      }
    }
  } finally {
    reader.releaseLock();
  }
}

/**************************
 * `annotate()`
 * -- Gets annotation information (definition, explanation, examples)
 **************************/
export async function annotate(args: AnnotateArgs, onPreview?: PreviewHandler): Promise<AnnotateResponse> {
  // Send the selected page-wide target index and the link map for the displayed panes.
  const body: AnnotateRequestDTO = {
    dictionary_first: args.dictionaryFirst,
    whole_expression: args.wholeExpression,
    src_lang: args.srcLang,
    tgt_lang: args.tgtLang,
    src: toDomainDTO(args.src),
    tgt: toDomainDTO(args.tgt),
    tgt_to_src: args.tgtToSrc,
    selection_ids: args.selectionIds,
    partner_ids: args.partnerIds,
    tgt_idx: args.tgtIdx,
  };

  const res = await timedFetch("/api/annotate", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: onPreview ? "application/x-ndjson" : "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  }, 190000);

  if (!res.ok) { 
    throw new Error("Failed to annotate");
  }

  const data: AnnotateResponseDTO = onPreview && res.headers.get("content-type")?.startsWith("application/x-ndjson")
    ? await readCard(res, onPreview)
    : await res.json();
  return {
    definition: toDefinition(data.definition),
    usage: {
      explanation: data.usage.explanation,
      examples: data.usage.examples,
    },
  };
}
