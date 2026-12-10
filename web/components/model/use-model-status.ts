"use client";

import { useShell } from "@/components/shell/studio-context";
import { modelStatus } from "./meta";

/**
 * Status of the model that runs this tab's language tasks, including the engine's own state: if the API stopped
 * answering (even after it answered once), every chip says "offline". Use it for the header chip, the composer chip
 * and the Reg-Watch model line, so the three always show the same tone and word.
 */
export function useModelStatus(provider: string) {
  const { state, stateDown } = useShell();
  return { state, stateDown, status: modelStatus(provider, state, stateDown) };
}
