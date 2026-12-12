// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useEffect, useState } from "react";

import { AppShell, type Route } from "./components/AppShell";
import { AboutPage } from "./pages/AboutPage";
import { EnginesPage } from "./pages/EnginesPage";
import { ExplorerPage } from "./pages/ExplorerPage";
import { FoundryPage } from "./pages/FoundryPage";
import { SystemPage } from "./pages/SystemPage";

const ROUTES: readonly Route[] = ["explorer", "foundry", "engines", "system", "about"];

/** Hash routing (#/explorer) keeps the built app servable as static files with no server rewrites. */
export function routeFromHash(hash: string): Route {
  const name = hash.replace(/^#\/?/, "").split("?")[0] ?? "";
  return (ROUTES as readonly string[]).includes(name) ? (name as Route) : "explorer";
}

/** The position requested by a link such as #/explorer?fen=..., if any. */
export function fenFromHash(hash: string): string | null {
  const query = hash.split("?")[1];
  if (!query) return null;
  const fen = new URLSearchParams(query).get("fen");
  return fen?.trim() ? fen.trim() : null;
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
  return (
    <AppShell route={route}>
      {route === "explorer" ? <ExplorerPage key={initialFen ?? "start"} initialFen={initialFen} /> : null}
      {route === "foundry" ? <FoundryPage /> : null}
      {route === "engines" ? <EnginesPage /> : null}
      {route === "system" ? <SystemPage /> : null}
      {route === "about" ? <AboutPage /> : null}
    </AppShell>
  );
}
