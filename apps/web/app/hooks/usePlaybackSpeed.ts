"use client";

import { useSyncExternalStore } from "react";

export const playbackSpeeds = [0.5, 0.75, 1] as const;
export type PlaybackSpeed = typeof playbackSpeeds[number];

const storageKey = "babeling.playbackSpeed";
const listeners = new Set<() => void>();
let currentSpeed: PlaybackSpeed | undefined;

export function getPlaybackSpeed(): PlaybackSpeed {
  if (currentSpeed === undefined) {
    currentSpeed = 1;
    try {
      const stored = Number(window.localStorage.getItem(storageKey));
      currentSpeed = playbackSpeeds.find(speed => speed === stored) ?? 1;
    } catch {
      // The preference still works for this session when storage is unavailable.
    }
  }
  return currentSpeed;
}

export function setPlaybackSpeed(speed: PlaybackSpeed, persist: boolean) {
  currentSpeed = speed;
  try {
    if (persist) window.localStorage.setItem(storageKey, String(speed));
  } catch {
    // Keep the in-memory preference.
  }
  listeners.forEach(notify => notify());
}

function subscribe(notify: () => void) {
  listeners.add(notify);
  return () => { listeners.delete(notify); };
}

export function usePlaybackSpeed() {
  return useSyncExternalStore(subscribe, getPlaybackSpeed, (): PlaybackSpeed => 1);
}
