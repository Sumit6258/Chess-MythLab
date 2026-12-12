// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Thin typed client for the local API. All chess rules live on the server.

import type {
  About,
  ApiErrorDetail,
  BoardStateResponse,
  Diagnostics,
  FeaturesResponse,
  PgnImportResponse,
} from "../types/api";

export class ApiError extends Error {
  readonly status: number;
  readonly detail: ApiErrorDetail;

  constructor(status: number, detail: ApiErrorDetail) {
    super(detail.message ?? `Request failed with status ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

/** Normalise FastAPI error bodies (custom handlers and Pydantic validation) to one shape. */
export function toErrorDetail(body: unknown): ApiErrorDetail {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return { message: detail };
    if (Array.isArray(detail)) {
      const first = detail[0] as { msg?: string; loc?: unknown[] } | undefined;
      return {
        type: "validation_error",
        message: first?.msg ? `Invalid request: ${first.msg}` : "Invalid request.",
      };
    }
    if (detail && typeof detail === "object") return detail as ApiErrorDetail;
  }
  return { message: "Unexpected response from the server." };
}

async function request<T>(path: string, init?: RequestInit, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      signal,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new ApiError(0, {
      type: "network_error",
      message: "Cannot reach the Chess MythLab API. Start it with 'mythlab serve'.",
    });
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, toErrorDetail(body));
  return body as T;
}

export const api = {
  boardState(startFen: string, moves: string[], signal?: AbortSignal) {
    return request<BoardStateResponse>(
      "/api/board/state",
      { method: "POST", body: JSON.stringify({ start_fen: startFen, moves }) },
      signal,
    );
  },
  features(fen: string, signal?: AbortSignal) {
    return request<FeaturesResponse>(
      `/api/board/features?${new URLSearchParams({ fen }).toString()}`,
      undefined,
      signal,
    );
  },
  importPgn(pgn: string) {
    return request<PgnImportResponse>("/api/board/pgn/import", {
      method: "POST",
      body: JSON.stringify({ pgn }),
    });
  },
  exportPgn(startFen: string, moves: string[]) {
    return request<{ pgn: string }>("/api/board/pgn/export", {
      method: "POST",
      body: JSON.stringify({ start_fen: startFen, moves }),
    });
  },
  diagnostics(signal?: AbortSignal) {
    return request<Diagnostics>("/api/system/diagnostics", undefined, signal);
  },
  about(signal?: AbortSignal) {
    return request<About>("/api/system/about", undefined, signal);
  },
};
