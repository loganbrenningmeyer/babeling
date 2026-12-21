import "server-only";
import { resolve } from "node:path";
import { ARABIC_BETA } from "@/types/langs";

export const enabled = process.env.NODE_ENV === "development" && ARABIC_BETA;
export const directory = resolve(process.cwd(), "../../work/arabic-audio");
