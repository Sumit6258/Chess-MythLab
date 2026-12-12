// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Thin typed client for the local API. All chess rules live on the server.

import type {
  About,
  ApiErrorDetail,
  BoardStateResponse,
  Dataset,
  DatasetDetail,
  DatasetStats,
  AnalysisResult,
  Diagnostics,
  Engine,
  EngineCandidate,
  EngineProfile,
  FeaturesResponse,
  Job,
  JobsResponse,
  PgnImportResponse,
  PositionFilters,
  PositionPage,
  ProfileSpec,
} from "../types/api";

/** Build a query string, dropping unset and false values. */
export function toQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === false || value === "") continue;
    query.set(key, String(value));
  }
  return query.toString();
}

const ds = (id: string) => `/api/datasets/${encodeURIComponent(id)}`;
const eng = (id: string) => `/api/engines/${encodeURIComponent(id)}`;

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
  datasets(signal?: AbortSignal) {
    return request<Dataset[]>("/api/datasets", undefined, signal);
  },
  dataset(id: string, signal?: AbortSignal) {
    return request<DatasetDetail>(ds(id), undefined, signal);
  },
  datasetStats(id: string, signal?: AbortSignal) {
    return request<DatasetStats>(`${ds(id)}/stats`, undefined, signal);
  },
  createDataset(name: string, params: Record<string, unknown>) {
    return request<{ dataset: Dataset; job_id: string }>("/api/datasets", {
      method: "POST",
      body: JSON.stringify({ name, params }),
    });
  },
  removeDataset(id: string, confirmName: string) {
    return request<{ removed: string; moved_to: string }>(`${ds(id)}/remove`, {
      method: "POST",
      body: JSON.stringify({ confirm_name: confirmName }),
    });
  },
  positions(id: string, filters: PositionFilters, after: number, limit = 50, signal?: AbortSignal) {
    return request<PositionPage>(`${ds(id)}/positions?${toQuery({ ...filters, after, limit })}`, undefined, signal);
  },
  exportUrl(id: string, filters: PositionFilters, format: "fen" | "csv", limit: number) {
    return `${ds(id)}/export?${toQuery({ ...filters, format, limit })}`;
  },
  jobs(signal?: AbortSignal) {
    return request<JobsResponse>("/api/jobs", undefined, signal);
  },
  cancelJob(id: string) {
    return request<Job>(`/api/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST" });
  },
  engines(signal?: AbortSignal) {
    return request<Engine[]>("/api/engines", undefined, signal);
  },
  engine(id: string, signal?: AbortSignal) {
    return request<Engine>(eng(id), undefined, signal);
  },
  engineCandidates(signal?: AbortSignal) {
    return request<EngineCandidate[]>("/api/engines/candidates", undefined, signal);
  },
  registerEngine(path: string, displayName?: string) {
    return request<{ engine: Engine; created: boolean }>("/api/engines", {
      method: "POST",
      body: JSON.stringify({ path, display_name: displayName || null }),
    });
  },
  retireEngine(id: string) {
    return request<Engine>(`${eng(id)}/retire`, { method: "POST" });
  },
  createProfile(id: string, spec: ProfileSpec) {
    return request<EngineProfile>(`${eng(id)}/profiles`, { method: "POST", body: JSON.stringify(spec) });
  },
  queueEngineCheck(id: string, body: { kind: "bench" | "determinism"; profile_id?: string; nodes?: number }) {
    return request<{ job_id: string }>(`${eng(id)}/checks`, { method: "POST", body: JSON.stringify(body) });
  },
  analyse(id: string, body: { fen: string; profile_id?: string; multipv?: number }, signal?: AbortSignal) {
    return request<AnalysisResult>(`${eng(id)}/analyse`, { method: "POST", body: JSON.stringify(body) }, signal);
  },
  engineLog(id: string, lines = 200, signal?: AbortSignal) {
    return request<{ lines: string[] }>(`${eng(id)}/log?lines=${lines}`, undefined, signal);
  },
  resumeJob(id: string) {
    return request<Job>(`/api/jobs/${encodeURIComponent(id)}/resume`, { method: "POST" });
  },
};
