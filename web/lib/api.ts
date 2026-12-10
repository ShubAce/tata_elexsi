"use client";

import { createContext, useContext } from "react";
import useSWR, { mutate as globalMutate, type SWRConfiguration } from "swr";
import type { JobView } from "./types";

/** Error from the LabelTwin API; ``status`` 409 = refused or busy (another job writes engine state). */
export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : (detail as { message?: string })?.message ?? `HTTP ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

/** What a person sees when the engine cannot be reached (the Next proxy answers 500 "Internal Server Error"). */
export const ENGINE_DOWN = "The LabelTwin engine (API) is not answering — try again in a few seconds.";

async function handle<T>(res: Response): Promise<T> {
  const text = await res.text();
  let body: unknown = null;
  let json = !text;
  if (text) {
    try {
      body = JSON.parse(text);
      json = true;
    } catch {
      body = null;
    }
  }
  if (!res.ok) {
    const detail = (body as { detail?: unknown } | null)?.detail ?? body;
    throw new ApiError(res.status, detail ?? (res.status >= 500 ? ENGINE_DOWN : text.slice(0, 200) || res.statusText || `HTTP ${res.status}`));
  }
  if (!json) throw new ApiError(res.status, "The LabelTwin API sent an answer that is not JSON.");
  return body as T;
}

/** fetch, with a network failure (engine stopped, no proxy) turned into an ApiError a person can read */
async function send(path: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(path, init);
  } catch {
    throw new ApiError(0, ENGINE_DOWN);
  }
}

/** GET /api/... (JSON) */
export async function apiGet<T>(path: string): Promise<T> {
  return handle<T>(await send(path, { cache: "no-store" }));
}

/** POST JSON to /api/... */
export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return handle<T>(
    await send(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  );
}

/** POST multipart (file upload) to /api/... */
export async function apiUpload<T>(path: string, form: FormData): Promise<T> {
  return handle<T>(await send(path, { method: "POST", body: form }));
}

/** SWR hook for a GET endpoint (``null`` path = don't fetch). */
export function useApi<T>(path: string | null, config?: SWRConfiguration<T>) {
  return useSWR<T>(path, (p: string) => apiGet<T>(p), { revalidateOnFocus: false, keepPreviousData: true, ...config });
}

/** Re-fetch every cached GET (after an action changed engine state: approvals, recompiles, reset). */
export function refreshAll() {
  return globalMutate(() => true);
}

/**
 * Poll a background job until it leaves "running" (every 400 ms). Pass ``null`` when there is no job.
 * ``dedupingInterval: 0``: with SWR's default (2 s) every poll inside 2 s of the last answer reuses that answer, so the
 * job was really polled every 2 s and a 1.4 s Gemini task showed its result up to a second late.
 */
export function useJob<R = unknown>(jobId: string | null, onDone?: (job: JobView<R>) => void) {
  return useSWR<JobView<R>>(jobId ? `/api/jobs/${jobId}` : null, (p: string) => apiGet<JobView<R>>(p), {
    refreshInterval: (data) => (data && data.status !== "running" ? 0 : 400),
    dedupingInterval: 0,
    revalidateOnFocus: false,
    onSuccess: (data) => {
      if (data.status !== "running" && onDone) onDone(data);
    },
  });
}

/* ---------------------------------------------------------------- language-model provider (sidebar choice) */
export const PROVIDER_KEY = "labeltwin.provider";

export interface ProviderCtx {
  /** the provider that runs this tab's language tasks: the tab's own choice, else the server default */
  provider: string;
  /** this tab's own choice ("" = follow the server default) - restored when a switch fails */
  choice?: string;
  setProvider: (p: string) => void;
}

export const ProviderContext = createContext<ProviderCtx>({ provider: "ollama", setProvider: () => {} });

/** The language-model provider chosen in the sidebar: send it with every language task. */
export function useProvider() {
  return useContext(ProviderContext);
}
