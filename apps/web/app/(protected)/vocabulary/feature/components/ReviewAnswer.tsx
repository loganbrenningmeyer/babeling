import type { ReactNode, Ref } from "react";
import ReactMarkdown from "react-markdown";
import { useMessages } from "@/app/hooks/useMessages";
import type { ReviewMode } from "../reviewQueue";
import { spellingDifference } from "../dictation";

export function ReviewAnswer({
  mode, selected, answerKey, expression, lemma, word, gloss, explanation, readingLanguage,
  referenceLanguage, pronunciation, answerRef, revealed, children, compact = false,
}: {
  mode: ReviewMode;
  selected: string | null;
  answerKey: string;
  expression: string;
  lemma: string;
  word: string;
  gloss: string;
  explanation: string;
  readingLanguage: string;
  referenceLanguage: string;
  pronunciation: ReactNode;
  answerRef?: Ref<HTMLElement>;
  revealed: boolean;
  children?: ReactNode;
  compact?: boolean;
}) {
  const m = useMessages();
  const copy = m.vocabulary.review;
  const cloze = mode === "fillBlank";
  const reverse = mode === "reverseRecall";
  const choiceLanguage = cloze ? readingLanguage : referenceLanguage;
  const dictation = mode === "listeningRecall";
  const difference = dictation && selected ? spellingDifference(selected, expression) : null;
  const correct = dictation ? selected !== null && !difference : selected === answerKey;
  const feedbackPanel = !selected || ((cloze || dictation) && !correct) ? "bg-index-blue/15"
    : correct ? "bg-emerald-100 dark:bg-emerald-950" : "bg-red-100 dark:bg-red-950";
  const wordFirst = dictation || cloze || reverse || !gloss.trim();
  const largeText = compact ? "text-2xl font-bold leading-tight" : "text-[clamp(1.6875rem,1.03125rem_+_1.5vw,2.4375rem)] leading-none font-bold tracking-tight";
  const smallText = compact ? "text-lg font-semibold leading-tight text-muted-foreground" : "text-[1.5rem] leading-none font-semibold text-muted-foreground";

  const wordRow = (
    <div className="flex items-center gap-1">
      <p id="review-expression" dir="auto" lang={readingLanguage} className={`min-w-0 ${wordFirst ? largeText : smallText}`}>{word}</p>
      {pronunciation}
    </div>
  );
  const glossRow = gloss.trim() && (
    <p id="review-gloss" dir="auto" lang={referenceLanguage} className={wordFirst ? smallText : largeText}>{gloss}</p>
  );
  const answerLabels = !glossRow ? "review-expression"
    : wordFirst ? "review-expression review-gloss" : "review-gloss review-expression";

  return (
    <section id="review-answer" ref={answerRef} hidden={!revealed} tabIndex={-1} aria-labelledby={`${selected ? "choice-result " : ""}review-meaning ${answerLabels}`}
      className="focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-index-blue">
      <div className={`${feedbackPanel} ${compact ? "p-3 text-sm" : "px-4 py-4 sm:px-5 sm:py-5"}`}>
        {selected && <p id="choice-result" className={compact ? "mb-1 font-semibold" : "mb-3 text-sm font-semibold"}>
          {correct ? <span className="text-emerald-900 dark:text-emerald-200">✓ {copy.correctChoice}</span>
            : difference ? <>
              {copy.youTyped}<span className="mx-2">·</span>
              <bdi lang={readingLanguage} className="break-words font-serif text-lg">
                {difference.typed.map((letter, index) => difference.wrong.has(index)
                  ? <mark key={index} className="bg-red-200 text-red-950 dark:bg-red-900 dark:text-red-100">{letter}</mark>
                  : letter)}
              </bdi>
            </>
            : cloze ? copy.originalAnswer
            : <span className="text-red-900 dark:text-red-200">✗ {copy.incorrectChoice} · <s dir="auto" lang={choiceLanguage}>{selected}</s></span>}
        </p>}
        <h3 id="review-meaning" className="sr-only">{copy.meaning}</h3>
        <div className="space-y-1 break-words font-serif">
          {wordFirst ? wordRow : glossRow}
          {wordFirst ? glossRow : wordRow}
          {lemma !== expression && (
            <p className="text-sm text-muted-foreground">
              {reverse ? m.vocabulary.inContext : m.reader.annotationCard.baseForm}{" "}
              <strong dir="auto" lang={readingLanguage}>{reverse ? expression : lemma}</strong>
            </p>
          )}
        </div>
        {explanation && <div dir="auto" lang={referenceLanguage} className="mt-2 space-y-2 break-words leading-relaxed">
          <ReactMarkdown>{explanation}</ReactMarkdown>
        </div>}
      </div>
      {children}
    </section>
  );
}
