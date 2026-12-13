// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The frontend against a public server: hidden administration, sign-in prompts,
// uploads instead of paths, account deletion, and refusal of non-JSON answers.

import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { noticeFromHash, routeFromHash } from "./App";
import { AppShell } from "./components/AppShell";
import { CreateDatasetForm } from "./foundry/CreateDatasetForm";
import { buildParams, initialForm } from "./foundry/logic";
import { AccountPage } from "./pages/AccountPage";
import { EnginesPage } from "./pages/EnginesPage";
import { FoundryPage } from "./pages/FoundryPage";
import { ApiError, api } from "./services/api";
import { SessionContext, deriveSession } from "./services/session";
import type { Dataset, PublicLimits, SessionInfo } from "./types/api";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const LIMITS: PublicLimits = {
  requests_per_minute: 60,
  analyses_per_minute: 4,
  analyses_per_day: 30,
  analysis_max_nodes: 200000,
  analysis_max_lines: 1,
  datasets: 3,
  positions_per_dataset: 50000,
  experiments: 10,
  units_per_experiment: 2000,
  storage_bytes: 200 * 1024 * 1024,
  upload_bytes: 25 * 1024 * 1024,
  queued_jobs: 3,
  job_runs_per_day: 10,
  job_max_minutes: 15,
};

function publicInfo(signedIn: boolean): SessionInfo {
  return {
    mode: "public",
    signed_in: signedIn,
    user: signedIn
      ? {
          login: "octo",
          status: "active",
          created_at: "2026-12-12T00:00:00+00:00",
          deletion_requested_at: null,
          permanent_deletion_at: null,
        }
      : null,
    sign_in_available: true,
    limits: LIMITS,
    privacy: { deletion_grace_days: 7, backup_retention_days: 30, session_days: 14 },
  };
}

function withSession(info: SessionInfo, children: ReactNode) {
  return <SessionContext.Provider value={deriveSession(info, () => undefined)}>{children}</SessionContext.Provider>;
}

function json(body: unknown, status = 200, headers: Record<string, string> = {}) {
  return Promise.resolve(
    new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } }),
  );
}

const curated: Dataset = {
  id: "ds_c",
  name: "Lichess sample",
  kind: "pgn",
  status: "available",
  available: true,
  unavailable_reason: null,
  row_count: 10,
  size_bytes: 1000,
  seed: 0,
  params: {},
  parent_dataset_id: null,
  job_id: null,
  created_at: "2026-12-12T00:00:00",
  updated_at: "2026-12-12T00:00:00",
  owner: "public",
  provenance: { source_name: "Lichess open database", licence: "CC0-1.0", source_url: "https://database.lichess.org/" },
};

describe("api client against a static host", () => {
  it("refuses an HTML page returned with status 200", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("<!doctype html><title>Chess MythLab</title>", {
          status: 200,
          headers: { "content-type": "text/html" },
        }),
      ),
    );
    const error = await api.datasets().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).detail.type).toBe("not_api");
  });

  it("marks state-changing requests and sends credentials", async () => {
    const fetchMock = vi.fn().mockImplementation(() => json({ state: null }));
    vi.stubGlobal("fetch", fetchMock);
    await api.boardState("fen", []);
    await api.datasets();
    const [, post] = fetchMock.mock.calls[0] as [string, RequestInit];
    const [, get] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect((post.headers as Record<string, string>)["X-MythLab-Client"]).toBe("web");
    expect(post.credentials).toBe("include");
    expect((get.headers as Record<string, string>)["X-MythLab-Client"]).toBeUndefined();
  });

  it("reports when to retry after a rate limit", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockReturnValue(json({ detail: { type: "rate_limited", message: "Limit reached" } }, 429, { "retry-after": "42" })),
    );
    const error = (await api.datasets().catch((e: unknown) => e)) as ApiError;
    expect(error.status).toBe(429);
    expect(error.detail.retry_after).toBe(42);
  });
});

describe("session", () => {
  it("treats a deployed build as public until the server answers", () => {
    expect(deriveSession(null, () => undefined, true).isPublic).toBe(true);
    expect(deriveSession(null, () => undefined, false).isPublic).toBe(false);
    const anonymous = deriveSession(publicInfo(false), () => undefined);
    expect([anonymous.isPublic, anonymous.canCreate]).toEqual([true, false]);
    expect(deriveSession(publicInfo(true), () => undefined).canCreate).toBe(true);
  });

  it("routes account and privacy pages and reads the sign-in outcome", () => {
    expect(routeFromHash("#/account?signin=failed")).toBe("account");
    expect(routeFromHash("#/privacy")).toBe("privacy");
    expect(noticeFromHash("#/account?signin=failed")).toBe("failed");
  });
});

describe("AppShell on a public server", () => {
  it("hides System and offers sign-in", () => {
    render(withSession(publicInfo(false), <AppShell route="explorer">x</AppShell>));
    expect(screen.queryByRole("link", { name: "System" })).toBeNull();
    const signIn = screen.getByRole("link", { name: /Sign in with GitHub/ });
    expect(signIn.getAttribute("href")).toContain("/api/auth/github/start?return_to=");
    expect(screen.getByRole("link", { name: "Privacy" })).toBeTruthy();
  });

  it("shows the signed-in login", () => {
    render(withSession(publicInfo(true), <AppShell route="account">x</AppShell>));
    expect(screen.getByRole("link", { name: /octo/ }).getAttribute("href")).toBe("#/account");
  });
});

describe("FoundryPage on a public server", () => {
  it("lets anonymous visitors browse curated data but not create", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        url.startsWith("/api/jobs") ? json({ worker: { alive: true, pid: null, current_job: null }, jobs: [] }) : json([curated]),
      ),
    );
    render(withSession(publicInfo(false), <FoundryPage />));
    fireEvent.click(await screen.findByRole("button", { name: /Lichess sample/ }));
    expect(screen.getByText("curated")).toBeTruthy();
    expect(screen.getByText("CC0-1.0")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Create dataset" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Remove…" })).toBeNull();
    expect(screen.getByRole("heading", { name: "Build private datasets" })).toBeTruthy();
  });
});

describe("CreateDatasetForm on a public server", () => {
  it("uploads the PGN file and creates the dataset from the upload", async () => {
    const fetchMock = vi.fn().mockReturnValue(
      json({ id: "upl_1", filename: "g.pgn", size_bytes: 3, sha256: "x", status: "available", created_at: "" }, 201),
    );
    vi.stubGlobal("fetch", fetchMock);
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(<CreateDatasetForm datasets={[]} onSubmit={onSubmit} publicMode />);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Mine" } });
    fireEvent.click(screen.getByRole("button", { name: "Create dataset" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/max games/);
    fireEvent.change(screen.getByLabelText("Max games"), { target: { value: "100" } });
    fireEvent.click(screen.getByRole("button", { name: "Create dataset" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/Choose a .pgn/);
    const file = new File(["1. e4 *"], "g.pgn", { type: "application/octet-stream" });
    fireEvent.change(screen.getByLabelText("PGN file"), { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Create dataset" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(String(fetchMock.mock.calls[0]?.[0])).toBe("/api/uploads?filename=g.pgn");
    const params = onSubmit.mock.calls[0]?.[1] as Record<string, unknown>;
    expect(params.upload_id).toBe("upl_1");
    expect(params.path).toBeUndefined();
  });

  it("builds path parameters locally and upload parameters publicly", () => {
    const form = { ...initialForm, name: "x", path: "/data/g.pgn", maxGames: "5" };
    expect(buildParams(form).params?.path).toBe("/data/g.pgn");
    const built = buildParams({ ...form, path: "" }, { uploadId: "upl_9", requireMaxGames: true });
    expect(built.params?.upload_id).toBe("upl_9");
  });
});

describe("AccountPage", () => {
  it("requires the login to be typed before deletion", async () => {
    const fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url === "/api/account/delete") {
        expect(JSON.parse(String(init?.body))).toEqual({ confirm_login: "octo" });
        return json({ status: "pending_deletion", permanent_deletion_at: "2026-12-19T00:00:00+00:00" });
      }
      return json({
        user: publicInfo(true).user,
        limits: LIMITS,
        usage: { datasets: 1, storage_bytes: 1000, analyses_today: 2, job_runs_today: 1 },
        uploads: [],
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(withSession(publicInfo(true), <AccountPage notice={null} />));
    fireEvent.click(await screen.findByRole("button", { name: "Delete my account…" }));
    const confirm = screen.getByRole("button", { name: "Delete account" }) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("GitHub login"), { target: { value: "octo" } });
    fireEvent.click(confirm);
    expect(await screen.findByRole("heading", { name: "Account deletion requested" })).toBeTruthy();
  });

  it("explains a failed sign-in", () => {
    render(withSession(publicInfo(false), <AccountPage notice="failed" />));
    expect(screen.getByText(/Sign-in did not complete/)).toBeTruthy();
  });
});

describe("EnginesPage on a public server", () => {
  it("shows published profiles without administration controls", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockReturnValue(
        json([
          {
            id: "eng_1",
            display_name: "Stockfish 17",
            uci_id_name: "Stockfish 17",
            uci_id_author: "the Stockfish developers",
            binary_sha256: "ab".repeat(32),
            status: "active",
            registered_at: null,
            last_ok_at: null,
            last_error: null,
            profiles: [
              {
                id: "prf_1",
                engine_id: "eng_1",
                name: "public-quick",
                threads: 1,
                hash_mb: 64,
                limit_type: "nodes",
                limit_value: 200000,
                multipv: 1,
                extra_options: {},
                sent_options: {},
                reproducible: true,
                reproducibility_notes: [],
                created_at: null,
                used_at: null,
              },
            ],
          },
        ]),
      ),
    );
    render(withSession(publicInfo(false), <EnginesPage />));
    expect(await screen.findByText("public-quick")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Register an engine" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Run benchmark" })).toBeNull();
    expect(screen.getByText(/Signing in raises these limits/)).toBeTruthy();
  });
});
