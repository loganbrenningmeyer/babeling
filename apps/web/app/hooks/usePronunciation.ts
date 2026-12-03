"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { WordTiming } from "@/lib/speechTiming";

import { getPlaybackSpeed, usePlaybackSpeed, type PlaybackSpeed } from "./usePlaybackSpeed";

export type ObservePronunciation = (signal: AbortSignal) =>
  (audio: HTMLAudioElement, timings: WordTiming[]) => void;

export function usePronunciation() {
  const requestRef = useRef<AbortController | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const fixedRateRef = useRef<PlaybackSpeed | undefined>(undefined);
  const urlRef = useRef<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const speed = usePlaybackSpeed();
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

  const play = useCallback(async (text: string, tgtLang?: string, observe?: ObservePronunciation, key?: string, fixedRate?: PlaybackSpeed) => {
    stop();
    const request = new AbortController();
    requestRef.current = request;
    const onPlaying = observe?.(request.signal);
    setActiveKey(key ?? null);
    setLoading(true);

    const fail = (message: string) => {
      if (request.signal.aborted) return;
      stop();
      setError(message);
    };

    try {
      const res = await fetch("/api/pronounce", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, tgt_lang: tgtLang, include_word_timings: observe ? true : undefined }),
        signal: request.signal,
      });
      if (!res.ok) throw new Error(`Pronunciation failed (${res.status})`);

      let blob: Blob;
      let timings: WordTiming[] = [];
      if (res.headers.get("content-type")?.includes("application/json")) {
        const data: { audioContent: string; wordTimings: WordTiming[] } = await res.json();
        const bytes = Uint8Array.from(atob(data.audioContent), char => char.charCodeAt(0));
        blob = new Blob([bytes], { type: "audio/mpeg" });
        timings = data.wordTimings;
      } else {
        blob = await res.blob();
      }
      if (request.signal.aborted) return;
      const url = URL.createObjectURL(blob);
      urlRef.current = url;
      const audio = new Audio(url);
      audioRef.current = audio;
      fixedRateRef.current = fixedRate;
      audio.playbackRate = fixedRate ?? getPlaybackSpeed();
      audio.onplaying = () => {
        audio.onplaying = null;
        onPlaying?.(audio, timings);
        setLoading(false);
        setPlaying(true);
      };
      audio.onended = stop;
      audio.onerror = () => fail("Audio playback failed");
      await audio.play();
    } catch (e) {
      fail(e instanceof Error ? e.message : "Pronunciation failed");
    }
  }, [stop]);

  return { speed, play, stop, activeKey, loading, playing, error };
}
