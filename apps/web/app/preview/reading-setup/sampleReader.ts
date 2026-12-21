import type { TextLang } from "@/types/langs";
import type { AlignmentMap, TokenBlock } from "@/app/(protected)/documents/feature/types/pageTranslation";
import type { ReaderSession } from "@/app/(protected)/documents/feature/types/readerSession";
import type { WordTiming } from "@/lib/speechTiming";

import arabic from "./sampleArabic.json";
import arabicClips from "./sampleArabicClips.json";
import book from "./sampleBook.json";
import directLinks from "./sampleDirectLinks.json";
import clips from "./sampleClips.json";

export type SampleLang = keyof typeof book.blocks | "ar";

type Clip = { clip: string; timings: WordTiming[]; ipa?: string };
const audio: Record<SampleLang, Record<string, Clip>> = { ...clips, ar: arabicClips };
const blocks: Record<SampleLang, TokenBlock> = { ...book.blocks, ar: arabic.block };
const savedLinks: Record<Exclude<SampleLang, "en" | "ar">, AlignmentMap> = book.links;

export const sampleBook = { author: book.author, titles: {
  ...book.titles,
  ja: "不思議の国のアリス",
  ko: "이상한 나라의 앨리스",
  pt: "As aventuras de Alice no País das Maravilhas",
  ar: "مغامرات أليس في بلاد العجائب",
} };

export function hasInteractiveSample(language: string): language is SampleLang {
  return Object.prototype.hasOwnProperty.call(blocks, language);
}

export function sampleText(language: TextLang) {
  if (language === "ja") {
    return "アリスは、川岸で姉のそばに座って何もせずにいるのに、すっかり飽きてきました。一度か二度、姉が読んでいる本をのぞいてみましたが、絵も会話もありません。「絵も会話もない本なんて、何の役に立つのかしら」とアリスは思いました。\n\nそこで、ヒナギクの花輪を作るのは、わざわざ立ち上がって花を摘みに行くほど楽しいことかしらと考えていました（暑さで眠くて頭がぼんやりしていたので、考えられる範囲でのことですが）。そのとき突然、ピンクの目をした白ウサギが、すぐそばを走り抜けました。";
  }
  if (language === "ko") {
    return "앨리스는 강둑에 언니와 나란히 앉아 아무것도 하지 않는 게 슬슬 지겨워졌어요. 언니가 읽는 책을 한두 번 들여다봤지만 그림도 대화도 없었어요. ‘그림도 대화도 없는 책이 무슨 소용이람?’ 앨리스는 생각했어요.\n\n그래서 데이지 꽃목걸이를 만드는 재미가 굳이 일어나 꽃을 따러 갈 만큼 클지 생각해 보았어요. 더운 날씨에 졸리고 머리가 멍해서 생각이 잘 되지는 않았지만요. 바로 그때 분홍색 눈을 가진 흰 토끼 한 마리가 느닷없이 바로 옆을 달려 지나갔어요.";
  }
  if (language === "pt") {
    return "Alice já estava se cansando de ficar sentada ao lado da irmã na margem do rio, sem ter o que fazer. Uma ou duas vezes, tinha espiado o livro que a irmã lia, mas não havia figuras nem diálogos. “E para que serve um livro”, pensou Alice, “sem figuras nem diálogos?”\n\nEntão, tentava decidir (na medida do possível, pois o calor a deixava sonolenta e meio boba) se o prazer de fazer uma corrente de margaridas compensava o trabalho de se levantar e colher as flores, quando, de repente, um Coelho Branco de olhos cor-de-rosa passou correndo bem perto dela.";
  }
  const { words, spaces } = blocks[language];
  return words.map((word, index) => word + spaces[index]).join("").trim();
}

export function sampleAudioKey(text: string) {
  return text.normalize("NFC").toLowerCase().replace(/’/gu, "'")
    .replace(/\s+/gu, " ").replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{M}\p{N}]+$/gu, "");
}

export function sampleAudioClip(text: string, language?: string) {
  if (!language || !hasInteractiveSample(language)) return;
  const clip = audio[language][sampleAudioKey(text)];
  if (clip) return { url: `/reading-setup-audio/alice/${language}/${clip.clip}.mp3`, timings: clip.timings };
}

export function sampleIpa(text: string, language: SampleLang) {
  return audio[language][sampleAudioKey(text)]?.ipa;
}

function wordLinks(from: SampleLang, to: SampleLang): Record<number, number[]> {
  if (from === to) return {};
  if (from === "ar") return to === "ar" ? {} : arabic.links[to].srcToTgt;
  if (to === "ar") return arabic.links[from].tgtToSrc;
  if (from === "en") return to === "en" ? {} : savedLinks[to].srcToTgt;
  if (to === "en") return savedLinks[from].tgtToSrc;

  const pairs: Record<string, AlignmentMap> = directLinks;
  return from < to ? pairs[`${from}-${to}`].srcToTgt : pairs[`${to}-${from}`].tgtToSrc;
}

export function makeSampleSession(reading: SampleLang, reference: SampleLang): ReaderSession {
  const source = blocks[reference];
  return {
    srcText: sampleText(reference),
    tgtText: sampleText(reading),
    alignment: {
      src: source,
      tgt: blocks[reading],
      align: {
        srcToTgt: wordLinks(reference, reading),
        tgtToSrc: wordLinks(reading, reference),
      },
    },
    ui: { blurredSource: new Set(source.words.keys()), navSentId: -1, navParId: -1 },
  };
}
