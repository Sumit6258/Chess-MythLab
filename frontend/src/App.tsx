// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { Suspense, lazy, useEffect, useState } from "react";

import { AppShell, type Route } from "./components/AppShell";
import { AboutPage } from "./pages/AboutPage";
import { AccountPage } from "./pages/AccountPage";
import { EnginesPage } from "./pages/EnginesPage";
import { ExperimentsPage } from "./pages/ExperimentsPage";
import { ExplorerPage } from "./pages/ExplorerPage";
import { FoundryPage } from "./pages/FoundryPage";
import { HomePage } from "./pages/HomePage";
import { LocalOnlyPage } from "./pages/LocalOnlyPage";
import { PracticePage } from "./pages/PracticePage";
import { ProgressPage } from "./pages/ProgressPage";
import { PuzzlesPage } from "./pages/PuzzlesPage";
import { PrivacyPage } from "./pages/PrivacyPage";
import { PublishedDataPage } from "./pages/PublishedDataPage";
import { PublishedExperimentsPage } from "./pages/PublishedExperimentsPage";
import { SystemPage } from "./pages/SystemPage";
import { isStatic } from "./services/mode";
import { SessionProvider } from "./services/session";

// The course carries its lessons with it, so it is downloaded only when Learn is opened.
const ChessCoursePage = lazy(() =>
  import("./course").then(
    (course) => ({ default: course.ChessCoursePage }),
    () => ({ default: CourseUnavailable }),
  ),
);

function CourseUnavailable() {
  return (
    <div className="notice notice--error" role="alert">
      <p>The course could not be loaded. Check the connection, then reload the page.</p>
      <button type="button" className="button" onClick={() => window.location.reload()}>
        Reload
      </button>
    </div>
  );
}

const learnPage = (
  <Suspense fallback={<p className="muted">Loading the course.</p>}>
    <ChessCoursePage />
  </Suspense>
);

const ROUTES: readonly Route[] = [
  "home",
  "explorer",
  "practice",
  "puzzles",
  "learn",
  "progress",
  "foundry",
  "experiments",
  "engines",
  "system",
  "about",
  "account",
  "privacy",
];

/**
 * Hash routing (#/explorer) keeps the built app servable as static files with no server rewrites.
 * Route names are stable link targets; the labels people see are in AppShell.
 */
/** The ply a shared analysis link opens at (#/explorer?...&ply=12), or null. */
export function plyFromHash(hash: string): number | null {
  const text = new URLSearchParams(hash.split("?")[1] ?? "").get("ply");
  if (!text || !/^\d{1,4}$/.test(text)) return null;
  return Number(text);
}

/** Plies a review link may carry; longer lists are ignored rather than truncated. */
export const MAX_LINK_PLIES = 1200;

export function routeFromHash(hash: string): Route {
  const name = hash.replace(/^#\/?/, "").split("?")[0] ?? "";
  return (ROUTES as readonly string[]).includes(name) ? (name as Route) : "home";
}

/** The position requested by a link such as #/explorer?fen=..., if any. */
export function fenFromHash(hash: string): string | null {
  const query = hash.split("?")[1];
  if (!query) return null;
  const fen = new URLSearchParams(query).get("fen");
  return fen?.trim() ? fen.trim() : null;
}

/** Moves after the position in a link such as #/explorer?fen=...&moves=e2e4,e7e5. */
export function movesFromHash(hash: string): string[] {
  const query = hash.split("?")[1];
  if (!query) return [];
  const text = new URLSearchParams(query).get("moves");
  if (!text?.trim()) return [];
  const moves = text.trim().split(",");
  if (moves.length > MAX_LINK_PLIES || !moves.every((m) => /^[a-h][1-8][a-h][1-8][qrbn]?$/.test(m))) return [];
  return moves;
}

/** The band and puzzle in a link such as #/puzzles?band=b3&id=abcde. */
export function puzzleLinkFromHash(hash: string): { band: string | null; id: string | null } {
  const query = new URLSearchParams(hash.split("?")[1] ?? "");
  const band = query.get("band");
  const id = query.get("id");
  return {
    band: band && /^b[1-9]$/.test(band) ? band : null,
    id: id && /^[A-Za-z0-9]{5,8}$/.test(id) ? id : null,
  };
}

/** A question passed in a link such as #/experiments?question=..., if any. */
export function questionFromHash(hash: string): string | null {
  const query = hash.split("?")[1];
  if (!query) return null;
  const question = new URLSearchParams(query).get("question");
  return question?.trim() ? question.trim().slice(0, 1000) : null;
}

/** A published report requested by a link such as #/experiments?report=MYTH-0001.v1 (public site). */
export function reportFromHash(hash: string): string | null {
  const query = hash.split("?")[1];
  if (!query) return null;
  const report = new URLSearchParams(query).get("report");
  return report?.trim() ? report.trim().slice(0, 40) : null;
}

/** The outcome code the API adds after sign-in, e.g. #/account?signin=failed. */
export function noticeFromHash(hash: string): string | null {
  const query = hash.split("?")[1];
  if (!query) return null;
  return new URLSearchParams(query).get("signin");
}

export function App() {
  const [hash, setHash] = useState(() => window.location.hash);

  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const route = routeFromHash(hash);
  const initialFen = fenFromHash(hash);
  const initialMoves = movesFromHash(hash);
  const initialPly = plyFromHash(hash);
  const explorerKey = `${initialFen ?? "start"}|${initialMoves.join(",")}|${initialPly ?? ""}`;
  const puzzleLink = puzzleLinkFromHash(hash);
  if (isStatic()) {
    // The public static site: no API. Research pages read the published catalogue.
    return (
      <SessionProvider>
        <AppShell route={route}>
          {route === "home" ? <HomePage /> : null}
          {route === "explorer" ? (
            <ExplorerPage
              key={explorerKey}
              initialFen={initialFen}
              initialMoves={initialMoves}
              initialPly={initialPly}
            />
          ) : null}
          {route === "practice" ? <PracticePage key={initialFen ?? "saved"} initialFen={initialFen} /> : null}
          {route === "progress" ? <ProgressPage /> : null}
          {route === "learn" ? learnPage : null}
          {route === "puzzles" ? (
            <PuzzlesPage key={hash} initialBand={puzzleLink.band} initialId={puzzleLink.id} />
          ) : null}
          {route === "foundry" ? <PublishedDataPage /> : null}
          {route === "experiments" ? <PublishedExperimentsPage reportId={reportFromHash(hash)} /> : null}
          {route === "engines" || route === "system" || route === "account" ? <LocalOnlyPage page={route} /> : null}
          {route === "about" ? <AboutPage /> : null}
          {route === "privacy" ? <PrivacyPage /> : null}
        </AppShell>
      </SessionProvider>
    );
  }
  return (
    <SessionProvider>
      <AppShell route={route}>
        {route === "home" ? <HomePage /> : null}
        {route === "explorer" ? (
          <ExplorerPage key={explorerKey} initialFen={initialFen} initialMoves={initialMoves} initialPly={initialPly} />
        ) : null}
        {route === "practice" ? <PracticePage key={initialFen ?? "saved"} initialFen={initialFen} /> : null}
        {route === "progress" ? <ProgressPage /> : null}
        {route === "learn" ? learnPage : null}
        {route === "puzzles" ? (
          <PuzzlesPage key={hash} initialBand={puzzleLink.band} initialId={puzzleLink.id} />
        ) : null}
        {route === "foundry" ? <FoundryPage /> : null}
        {route === "experiments" ? (
          <ExperimentsPage key={questionFromHash(hash) ?? "none"} initialQuestion={questionFromHash(hash)} />
        ) : null}
        {route === "engines" ? <EnginesPage /> : null}
        {route === "system" ? <SystemPage /> : null}
        {route === "about" ? <AboutPage /> : null}
        {route === "account" ? <AccountPage notice={noticeFromHash(hash)} /> : null}
        {route === "privacy" ? <PrivacyPage /> : null}
      </AppShell>
    </SessionProvider>
  );
}
