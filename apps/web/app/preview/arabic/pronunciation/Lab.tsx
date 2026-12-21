"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Download,
  Play,
  Square,
  Star,
  Check,
  AudioLines,
} from "lucide-react";
import s from "./lab.module.css";

type Example = {
  slug: string;
  category: string;
  label: string;
  word: string;
  before: string;
  after: string;
  translation: string;
  aligned: string;
  passage: string;
  vocalized: string;
  ipa: string;
  phones: string;
  approximate: boolean;
  result: null | {
    vocalized: string;
    ipa: string | null;
    source: number;
    method: string;
  };
  meanings: { pos: string; gloss: string }[];
  clips: Record<string, string>;
};
const modes = { sentence: "Sentence", reader: "Reader clip", word: "Raw word" };
const methods = ["plain", "vowels", "ipa"];
const labels = ["Plain text", "Vowel marks", "IPA override"];
const voices = ["Aseel", "Taym", "Jad"];
const storageKey = "babeling-arabic-audition-v1";
type Reviews = Record<string, { choice?: string; note?: string }>;

export default function Lab({ cases: items }: { cases: Example[] }) {
  const [index, setIndex] = useState(0);
  const [mode, changeMode] = useState<keyof typeof modes>("sentence");
  const [rate, setRate] = useState(1);
  const [playing, setPlaying] = useState("");
  const [error, setError] = useState("");
  const [reviews, setReviews] = useState<Reviews>({});
  const [saveError, setSaveError] = useState(false);
  const audio = useRef<HTMLAudioElement>(null);
  const run = useRef(0);
  const row = items[index];
  const id = row.slug + "-" + mode;
  const review = reviews[id] ?? {};
  const a = row.result;
  useEffect(() => {
    const init = requestAnimationFrame(() => {
      try {
        setReviews(JSON.parse(localStorage.getItem(storageKey) || "{}") ?? {});
      } catch {
        setSaveError(true);
      }
    });
    const player = audio.current;
    return () => {
      cancelAnimationFrame(init);
      if (player) {
        player.onended = null;
        player.pause();
      }
    };
  }, []);
  function save(patch: Reviews[string]) {
    const data = { ...reviews, [id]: { ...review, ...patch } };
    setReviews(data);
    try {
      localStorage.setItem(storageKey, JSON.stringify(data));
      setSaveError(false);
    } catch {
      setSaveError(true);
    }
  }
  function stop() {
    run.current++;
    if (audio.current) {
      audio.current.pause();
      audio.current.onended = null;
    }
    setPlaying("");
    setError("");
  }
  function select(n: number) {
    stop();
    setIndex(n);
  }
  function play(keys: string[]) {
    const player = audio.current;
    if (!player) return;
    stop();
    if (keys.length === 1 && keys[0] === playing) return;
    const token = run.current;
    function next(n: number) {
      if (!player || token !== run.current || !player.isConnected) return;
      const key = keys[n];
      if (!key) {
        setPlaying("");
        return;
      }
      setPlaying(key);
      player.src =
        "/preview/arabic/pronunciation/clips/" + row.clips[mode + "-" + key];
      player.playbackRate = rate;
      player.onended = () => {
        if (n + 1 < keys.length) setTimeout(() => next(n + 1), 350);
        else setPlaying("");
      };
      void player.play().catch(() => {
        if (token === run.current) {
          setPlaying("");
          setError(
            "Could not play this clip. Try it again or reload the page."
          );
        }
      });
    }
    next(0);
  }
  function download() {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(reviews, null, 2)], { type: "application/json" })
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "arabic-listening-notes.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 500);
  }
  const values = [row.word, row.vocalized, "/" + row.ipa + "/"];
  return (
    <div className={s.lab}>
      <audio ref={audio} preload="none" />
      <div className={s.top}>
        <Link href="/preview/arabic">
          <ArrowLeft size={15} /> Arabic reader
        </Link>
        <button onClick={download}>
          <Download size={15} /> Export notes
        </button>
      </div>
      <header className={s.header}>
        <h1>Pronunciation lab</h1>
        <span>Arabic · Simba 3.5</span>
      </header>
      <div className={s.layout}>
        <nav className={s.list} aria-label="Examples">
          {items.map((item, i) => (
            <div key={item.slug}>
              {item.category !== items[i - 1]?.category && (
                <h2>{item.category}</h2>
              )}
              <button
                aria-current={index === i ? "true" : undefined}
                onClick={() => select(i)}
              >
                <span>
                  {item.label}
                  {(reviews[item.slug + "-sentence"]?.choice ||
                    reviews[item.slug + "-reader"]?.choice ||
                    reviews[item.slug + "-word"]?.choice) && (
                    <Check size={13} />
                  )}
                </span>
                <bdi lang="ar">{item.word}</bdi>
              </button>
            </div>
          ))}
        </nav>
        <div className={s.body}>
          <div className={s.caseNav}>
            <button
              aria-label="Previous example"
              onClick={() => select((index + items.length - 1) % items.length)}
            >
              <ChevronLeft size={18} />
            </button>
            <select
              aria-label="Example"
              value={index}
              onChange={(e) => select(Number(e.target.value))}
            >
              {items.map((r, i) => (
                <option key={r.slug} value={i}>
                  {i + 1} / {items.length} · {r.label}
                </option>
              ))}
            </select>
            <button
              aria-label="Next example"
              onClick={() => select((index + 1) % items.length)}
            >
              <ChevronRight size={18} />
            </button>
          </div>
          <section className={s.example}>
            <div className={s.reading}>
              <span lang="ar" dir="rtl">
                {row.vocalized}
              </span>
              <div>
                <strong>{row.label}</strong>
                <div className={s.ipa}>/{row.ipa}/</div>
              </div>
              <small className={a ? s.tag : s.manual}>
                {a?.method ?? "Manual reference"}
                {a && !a.ipa ? " · manual IPA" : ""}
              </small>
            </div>
            <p className={s.arabic} dir="rtl" lang="ar">
              {row.before}
              <mark>{row.word}</mark>
              {row.after}
            </p>
            <p className={s.translation}>{row.translation}</p>
            {row.approximate && (
              <p className={s.warning}>
                Speechify rejects /tˤ/ in IPA overrides. This column tests /t/
                instead. The Arabic inputs keep ط.
              </p>
            )}
            <details key={row.slug}>
              <summary>
                Aligned with <b>“{row.aligned}”</b> ·{" "}
                {row.passage === "controlled"
                  ? "Controlled example"
                  : "Reader passage"}
              </summary>
              <p>
                {a
                  ? "The reader selected a Wiktionary sense. " +
                    (a.ipa
                      ? "Its canonical spelling and IPA match this word."
                      : "The matching surface form supplies the vowels. The IPA is a listening reference.")
                  : "The resolver abstained. The marked spelling and IPA are hand-supplied listening references."}
              </p>
              {row.meanings.map((m, i) => (
                <p key={i}>
                  {i + 1}. <i>{m.pos}</i> · {m.gloss}
                </p>
              ))}
              <p>
                Speechify phones · <code>{row.phones}</code>
              </p>
            </details>
          </section>
          <div className={s.tools}>
            <div className={s.toggle}>
              {(Object.keys(modes) as (keyof typeof modes)[])
                .filter((m) => row.clips[m + "-aseel-plain"])
                .map((m) => (
                  <button
                    key={m}
                    aria-pressed={mode === m}
                    onClick={() => {
                      stop();
                      changeMode(m);
                    }}
                  >
                    {modes[m]}
                  </button>
                ))}
            </div>
            <div className={s.actions}>
              {playing && (
                <button onClick={stop}>
                  <Square size={12} fill="currentColor" /> Stop
                </button>
              )}
              <select
                aria-label="Speed"
                value={rate}
                onChange={(e) => {
                  const r = Number(e.target.value);
                  setRate(r);
                  if (audio.current) audio.current.playbackRate = r;
                }}
              >
                {[0.7, 0.85, 1, 1.15].map((v) => (
                  <option key={v} value={v}>
                    {v}×
                  </option>
                ))}
              </select>
            </div>
          </div>
          <p className={s.description}>
            {mode === "reader" ? (
              <>
                A short Arabic cue, <bdi lang="ar">الكلمة</bdi>, is spoken first
                and trimmed at the pause.
              </>
            ) : mode === "word" ? (
              "Synthesized alone. Listen for added sounds or trailing speech."
            ) : (
              "Compare the same sentence with changes to the highlighted word only."
            )}
          </p>
          <div className={s.grid}>
            <span className={s.voiceHead}>Voice</span>
            {methods.map((m, i) => (
              <button
                key={m}
                className={s.method}
                aria-label={"Compare voices for " + labels[i]}
                onClick={() =>
                  play(voices.map((v) => v.toLowerCase() + "-" + m))
                }
              >
                <span>{labels[i]}</span>
                <bdi lang={i === 2 ? "en" : "ar"}>{values[i]}</bdi>
              </button>
            ))}
            {voices.map((v) => (
              <div className={s.voice} key={v}>
                <button
                  className={s.compare}
                  aria-label={"Compare all methods for " + v}
                  onClick={() =>
                    play(methods.map((m) => v.toLowerCase() + "-" + m))
                  }
                >
                  {v}
                  <AudioLines size={16} />
                </button>
                {methods.map((m, i) => {
                  const key = v.toLowerCase() + "-" + m,
                    active = playing === key,
                    chosen = review.choice === key;
                  const name = v + " " + labels[i];
                  return (
                    <div
                      key={key}
                      className={s.cell}
                      data-active={active}
                      data-chosen={chosen}
                    >
                      <button
                        className={s.play}
                        aria-label={(active ? "Stop " : "Play ") + name}
                        onClick={() => play([key])}
                      >
                        {active ? (
                          <Square size={14} fill="currentColor" />
                        ) : (
                          <Play size={16} fill="currentColor" />
                        )}
                      </button>
                      <button
                        className={s.star}
                        aria-pressed={chosen}
                        aria-label={"Prefer " + name}
                        onClick={() =>
                          save({ choice: chosen ? undefined : key })
                        }
                      >
                        <Star
                          size={16}
                          fill={chosen ? "currentColor" : "none"}
                        />
                      </button>
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
          <div className={s.help} aria-live="polite">
            {error ||
              (playing
                ? "Playing " +
                  voices.find((v) => playing.startsWith(v.toLowerCase())) +
                  " · " +
                  labels[methods.indexOf(playing.split("-")[1])]
                : "Select a voice or column heading to compare clips. Star your favorite.")}
          </div>
          <label className={s.note}>
            Listening notes · {modes[mode]}
            <textarea
              rows={2}
              placeholder="Which vowels, pauses or sounds stood out?"
              value={review.note ?? ""}
              onChange={(e) => save({ note: e.target.value })}
            />
          </label>
          <p className={s.help}>
            {saveError
              ? "Browser storage unavailable. Export notes before leaving."
              : "Saved in this browser. Each playback mode has separate ratings."}
          </p>
          <p className={s.footer}>
            IPA overrides are experimental, especially for isolated words.
            Recordings by Speechify · Dictionary data from{" "}
            <a href="https://kaikki.org/dictionary/Arabic/">
              Wiktionary via Kaikki
            </a>
            .
          </p>
        </div>
      </div>
    </div>
  );
}
