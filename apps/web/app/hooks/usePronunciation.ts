"use client";

import { deadline } from "@/lib/timedFetch";
import { useCallback, useEffect, useRef, useState } from "react";
import type { WordTiming } from "@/lib/speechTiming";

import { getPlaybackSpeed, usePlaybackSpeed, type PlaybackSpeed } from "./usePlaybackSpeed";

export type ObservePronunciation = (signal: AbortSignal) =>
  (audio: HTMLAudioElement, timings: WordTiming[]) => void;

function waitForRetry(header: string | null, signal: AbortSignal) {
  const value = header?.trim() ?? "";
  const delay = /^\d+$/.test(value) ? Number(value) * 1000 : Date.parse(value) - Date.now();
  return new Promise<void>((resolve, reject) => {
    if (signal.aborted) throw signal.reason;
    function cancel() {
      clearTimeout(timer);
      reject(signal.reason);
    }
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", cancel);
      resolve();
    }, Number.isFinite(delay) ? Math.max(0, delay) : 1000);
    signal.addEventListener("abort", cancel, { once: true });
  });
}

export type ArabicReading = {
  source: number;
  vocalized: string | null;
  ipa: string | null;
  guidance: "ipa" | "vowels" | "plain";
  demoClip?: string;
};

type PronunciationError = "busy" | "unavailable";

export type LocalClip = { url: string; timings?: WordTiming[] };
type ResolveLocalClip = (text: string, language?: string) => LocalClip | undefined;

export function usePronunciation(resolveLocalClip?: ResolveLocalClip, localSpeed?: PlaybackSpeed) {
  const requestRef = useRef<AbortController | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const fixedRateRef = useRef<PlaybackSpeed | undefined>(undefined);
  const urlRef = useRef<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState<PronunciationError | null>(null);

  const savedSpeed = usePlaybackSpeed();
  const speed = localSpeed ?? savedSpeed;
  useEffect(() => {
    if (audioRef.current) audioRef.current.playbackRate = fixedRateRef.current ?? speed;
  }, [speed]);

  const cleanup = useCallback(() => {
    requestRef.current?.abort();
    requestRef.current = null;
    const audio = audioRef.current;
    if (audio) {
      audio.onended = audio.onerror = audio.onplaying = null;
      audio.pause();
      audioRef.current = null;
    }
    if (urlRef.current) {
      URL.revokeObjectURL(urlRef.current);
      urlRef.current = null;
    }
  }, []);

  useEffect(() => cleanup, [cleanup]);

  const stop = useCallback(() => {
    cleanup();
    setActiveKey(null);
    setLoading(false);
    setPlaying(false);
    setError(null);
  }, [cleanup]);

  const play = useCallback(async (text: string, tgtLang?: string, observe?: ObservePronunciation, key?: string, fixedRate?: PlaybackSpeed, headword = false, reading?: ArabicReading, options?: { autoplay?: boolean }) => {
    stop();
    const request = new AbortController();
    requestRef.current = request;

    setActiveKey(key ?? null);
    setLoading(true);

    const fail = (message: PronunciationError) => {
      if (request.signal.aborted) return;
      stop();
      setError(message);
    };

    try {
      if (headword && tgtLang === "ar" && !reading) return fail("unavailable");
      const onPlaying = observe?.(request.signal);
      let url: string;
      let timings: WordTiming[] = [];
      if (process.env.NODE_ENV === "development" && reading?.demoClip && /^[a-f0-9]{24}$/.test(reading.demoClip)) {
        url = "/preview/arabic/pronunciation/clips/" + reading.demoClip;
      } else if (resolveLocalClip) {
        const clip = resolveLocalClip(text, tgtLang);
        if (!clip) {
          fail("unavailable");
          return;
        }
        url = clip.url;
        timings = clip.timings ?? [];
      } else {
        const fetchAudio = () => fetch("/api/pronounce", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, tgt_lang: tgtLang, headword, arabic_source: reading?.source, include_word_timings: observe ? true : undefined }),
          signal: deadline(45000, request.signal),
        });
        let res = await fetchAudio();
        if (res.status === 429) {
          const retry = res.headers.get("Retry-After");
          if (retry && (Number(retry) > 10 || (!/^\d+$/.test(retry) && Date.parse(retry) - Date.now() > 10000))) {
            fail("busy");
            return;
          }
          await waitForRetry(res.headers.get("Retry-After"), request.signal);
          if (request.signal.aborted) return;
          res = await fetchAudio();
        }
        if (!res.ok) {
          fail(res.status === 429 ? "busy" : "unavailable");
          return;
        }

        let blob: Blob;
        if (res.headers.get("content-type")?.includes("application/json")) {
          const data: { audioContent: string; wordTimings: WordTiming[] } = await res.json();
          const bytes = Uint8Array.from(atob(data.audioContent), char => char.charCodeAt(0));
          blob = new Blob([bytes], { type: "audio/mpeg" });
          timings = data.wordTimings;
        } else {
          blob = await res.blob();
        }
        if (request.signal.aborted) return;
        url = URL.createObjectURL(blob);
        urlRef.current = url;
      }
      const audio = new Audio(url);
      audioRef.current = audio;
      fixedRateRef.current = fixedRate;
      audio.playbackRate = fixedRate ?? localSpeed ?? getPlaybackSpeed();
      const startup = setTimeout(() => fail("unavailable"), 15000);
      request.signal.addEventListener("abort", () => clearTimeout(startup), { once: true });
      audio.onplaying = () => {
        clearTimeout(startup);
        audio.onplaying = null;
        try { onPlaying?.(audio, timings); } catch { fail("unavailable"); return; }
        setLoading(false);
        setPlaying(true);
      };
      audio.onended = stop;
      audio.onerror = () => fail("unavailable");
      await audio.play();
    } catch (error) {
      if (request.signal.aborted) return;
      // A browser gesture requirement should leave the prompt available for manual play.
      if (options?.autoplay && error instanceof DOMException && error.name === "NotAllowedError") {
        stop();
        return;
      }
      fail("unavailable");
    }
  }, [localSpeed, resolveLocalClip, stop]);

  return { speed, play, stop, activeKey, loading, playing, error };
}
