// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Thin typed client for the Chess MythLab API, used in local mode only.
//
// Where the API lives: in local use the frontend and API share an origin (or
// the Vite dev proxy forwards /api), so paths stay relative; see mode.ts. The
// public static site has no backend: every request is refused before it is
// sent, so it can never fall back to "/api" on its own origin.

import type {
  About,
  AccountInfo,
  ApiErrorDetail,
  ChessComImportRequest,
  ChessComInfo,
  ExperimentAnalysis,
  ExperimentRun,
  RunsOverview,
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
  CreateExperimentBody,
  Evaluator,
  Experiment,
  ExperimentSpec,
  ExperimentTemplate,
  Job,
  JobsResponse,
  ParseResult,
  PopulationCount,
  PreviewResult,
  StoredPositionPage,
  Vocabulary,
  PgnImportResponse,
  PositionFilters,
  PositionPage,
  ProfileSpec,
  SessionInfo,
  Upload,
} from "../types/api";
import { apiBase, isStatic } from "./mode";

/** Absolute URL for an API path, for links the browser opens itself (downloads, sign-in). */
export function apiUrl(path: string): string {
  return `${apiBase()}${path}`;
}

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
const exp = (id: string) => `/api/experiments/${encodeURIComponent(id)}`;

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

function unreachable(): string {
  return apiBase()
    ? "Cannot reach the Chess MythLab server. Check the connection and try again shortly."
    : "Cannot reach the Chess MythLab API. Start it with 'mythlab serve'.";
}

/** Thrown instead of sending a request from the public static site. */
export class StaticModeError extends Error {
  constructor(path: string) {
    super(`This feature needs the local research lab (${path.split("?")[0]} is not available on the public site).`);
    this.name = "StaticModeError";
  }
}

/**
 * Parse a response body as JSON, refusing anything else.
 *
 * A static host that does not know a path often answers with its index.html
 * and status 200. Treating that page as data used to fail silently (empty
 * pages, no error); now it is a clear error instead.
 */
async function readJson(response: Response): Promise<unknown> {
  if (response.status === 204) return null;
  const type = response.headers.get("content-type") ?? "";
  const text = await response.text();
  if (type.includes("text/html") || /^\s*</.test(text)) {
    throw new ApiError(response.status, {
      type: "not_api",
      message: "The API address returned a web page instead of data. The API is not reachable at this address.",
    });
  }
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new ApiError(response.status, { type: "bad_response", message: "The server returned an unreadable answer." });
  }
}

async function request<T>(path: string, init?: RequestInit, signal?: AbortSignal): Promise<T> {
  if (isStatic()) throw new StaticModeError(path);
  const method = (init?.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = { ...((init?.headers as Record<string, string> | undefined) ?? {}) };
  if (init?.body !== undefined && !("Content-Type" in headers)) headers["Content-Type"] = "application/json";
  // Marks requests made by this application; the public API refuses
  // state-changing requests without it (cross-site request protection).
  if (method !== "GET") headers["X-MythLab-Client"] = "web";
  let response: Response;
  try {
    response = await fetch(apiUrl(path), { ...init, method, signal, headers, credentials: "include" });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new ApiError(0, { type: "network_error", message: unreachable() });
  }
  let body: unknown;
  try {
    body = await readJson(response);
  } catch (error) {
    if (!response.ok && error instanceof ApiError && error.detail.type === "bad_response") {
      throw new ApiError(response.status, { message: `Request failed with status ${response.status}.` });
    }
    throw error;
  }
  if (!response.ok) {
    const detail = toErrorDetail(body);
    const retry = response.headers.get("retry-after");
    if (response.status === 429 && retry && detail.retry_after === undefined) detail.retry_after = Number(retry);
    throw new ApiError(response.status, detail);
  }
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
    return apiUrl(`${ds(id)}/export?${toQuery({ ...filters, format, limit })}`);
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
  session(signal?: AbortSignal) {
    return request<SessionInfo>("/api/session", undefined, signal);
  },
  /** Where the browser goes to sign in; the API redirects back to `returnTo` afterwards. */
  signInUrl(returnTo: string) {
    return apiUrl(`/api/auth/github/start?${new URLSearchParams({ return_to: returnTo }).toString()}`);
  },
  signOut() {
    return request<null>("/api/auth/logout", { method: "POST" });
  },
  account(signal?: AbortSignal) {
    return request<AccountInfo>("/api/account", undefined, signal);
  },
  deleteAccount(confirmLogin: string) {
    return request<{ status: string; permanent_deletion_at: string }>("/api/account/delete", {
      method: "POST",
      body: JSON.stringify({ confirm_login: confirmLogin }),
    });
  },
  cancelAccountDeletion() {
    return request<{ user: SessionInfo["user"] }>("/api/account/cancel-deletion", { method: "POST" });
  },
  uploads(signal?: AbortSignal) {
    return request<Upload[]>("/api/uploads", undefined, signal);
  },
  uploadPgn(file: File) {
    return request<Upload>(`/api/uploads?${new URLSearchParams({ filename: file.name }).toString()}`, {
      method: "POST",
      body: file,
      headers: { "Content-Type": "application/octet-stream" },
    });
  },
  chessComInfo(signal?: AbortSignal) {
    return request<ChessComInfo>("/api/sources/chesscom", undefined, signal);
  },
  chessComArchives(username: string, signal?: AbortSignal) {
    return request<{ username: string; months: string[] }>(
      `/api/sources/chesscom/archives?${new URLSearchParams({ username }).toString()}`,
      undefined,
      signal,
    );
  },
  startChessComImport(body: ChessComImportRequest) {
    return request<{ job_id: string }>("/api/sources/chesscom/imports", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  removeUpload(id: string) {
    return request<{ removed: string }>(`/api/uploads/${encodeURIComponent(id)}/remove`, { method: "POST" });
  },
  templates(signal?: AbortSignal) {
    return request<ExperimentTemplate[]>("/api/templates", undefined, signal);
  },
  vocabulary(signal?: AbortSignal) {
    return request<Vocabulary>("/api/vocabulary", undefined, signal);
  },
  parseQuestion(text: string, signal?: AbortSignal) {
    return request<ParseResult>("/api/compiler/parse", { method: "POST", body: JSON.stringify({ text }) }, signal);
  },
  evaluators(signal?: AbortSignal) {
    return request<Evaluator[]>("/api/compiler/evaluators", undefined, signal);
  },
  experiments(signal?: AbortSignal) {
    return request<Experiment[]>("/api/experiments", undefined, signal);
  },
  experiment(id: string, signal?: AbortSignal) {
    return request<Experiment>(exp(id), undefined, signal);
  },
  createExperiment(body: CreateExperimentBody) {
    return request<{ experiment: Experiment }>("/api/experiments", { method: "POST", body: JSON.stringify(body) });
  },
  updateExperiment(id: string, spec: ExperimentSpec) {
    return request<Experiment>(exp(id), { method: "PUT", body: JSON.stringify({ spec }) });
  },
  experimentHistory(id: string, signal?: AbortSignal) {
    return request<Experiment[]>(`${exp(id)}/history`, undefined, signal);
  },
  experimentCount(id: string, signal?: AbortSignal) {
    return request<PopulationCount>(`${exp(id)}/count`, undefined, signal);
  },
  experimentPreview(id: string, n = 6, signal?: AbortSignal) {
    return request<PreviewResult>(`${exp(id)}/preview?${toQuery({ n })}`, undefined, signal);
  },
  lockExperiment(id: string, confirmId: string) {
    return request<{ job_id: string }>(`${exp(id)}/lock`, {
      method: "POST",
      body: JSON.stringify({ confirm_id: confirmId }),
    });
  },
  verifyExperiment(id: string) {
    return request<{ job_id: string }>(`${exp(id)}/verify`, { method: "POST" });
  },
  newExperimentVersion(id: string) {
    return request<{ experiment: Experiment }>(`${exp(id)}/versions`, { method: "POST" });
  },
  removeExperiment(id: string, confirmId: string) {
    return request<{ removed: string }>(`${exp(id)}/remove`, {
      method: "POST",
      body: JSON.stringify({ confirm_id: confirmId }),
    });
  },
  experimentRuns(id: string, signal?: AbortSignal) {
    return request<RunsOverview>(`/api/experiments/${encodeURIComponent(id)}/runs`, undefined, signal);
  },
  startRun(id: string, body: { purpose: "primary" | "sensitivity_budget"; profile_id?: string }) {
    return request<{ run: ExperimentRun; job_id: string }>(`/api/experiments/${encodeURIComponent(id)}/runs`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  analyseExperiment(id: string) {
    return request<{ job_id: string }>(`/api/experiments/${encodeURIComponent(id)}/analyses`, { method: "POST" });
  },
  experimentAnalysis(id: string, signal?: AbortSignal) {
    return request<ExperimentAnalysis>(`/api/experiments/${encodeURIComponent(id)}/analysis`, undefined, signal);
  },
  experimentPositions(id: string, after = 0, limit = 60, signal?: AbortSignal) {
    return request<StoredPositionPage>(`${exp(id)}/positions?${toQuery({ after, limit })}`, undefined, signal);
  },
  experimentSpecUrl(id: string) {
    return apiUrl(`${exp(id)}/spec`);
  },
  job(id: string, signal?: AbortSignal) {
    return request<Job>(`/api/jobs/${encodeURIComponent(id)}`, undefined, signal);
  },
};
