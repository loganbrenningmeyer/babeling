"use client";

import { createContext } from "react";

export type ReaderAction =
  | { kind: "definition"; index: number; swapped: boolean }
  | { kind: "explain"; index: number; swapped: boolean }
  | { kind: "pronunciation"; text: string; language: string; swapped: boolean }
  | { kind: "continue" }
  | { kind: "leave"; destination: string };

export type ReadingIntent = {
  nonce: string;
  documentId: number;
  pageId: number;
  reference: string;
  action: ReaderAction;
};

export const intentKey = "babeling.guestReading";
export function readIntent(
  nonce: string | null | undefined
): ReadingIntent | null {
  if (!nonce) return null;
  try {
    const value = JSON.parse(sessionStorage.getItem(intentKey) ?? "null");
    if (value?.nonce !== nonce || !Number.isSafeInteger(value.documentId) ||
        !Number.isSafeInteger(value.pageId) || typeof value.reference !== "string") return null;
    const action = value.action;
    if (action?.kind === "continue" ||
        (action?.kind === "leave" && typeof action.destination === "string") ||
        ((action?.kind === "definition" || action?.kind === "explain") && Number.isSafeInteger(action.index) && action.index >= 0) ||
        (action?.kind === "pronunciation" && typeof action.text === "string" && typeof action.language === "string")) {
      return value;
    }
    return null;
  } catch {
    return null;
  }
}

export const GuestAccess = createContext<{
  request: (action: ReaderAction) => void;
  imageBase: string;
  dictionaryUrl: string;
} | null>(null);
