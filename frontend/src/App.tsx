// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useEffect, useState } from "react";

import { AppShell, type Route } from "./components/AppShell";
import { AboutPage } from "./pages/AboutPage";
import { ExplorerPage } from "./pages/ExplorerPage";
import { SystemPage } from "./pages/SystemPage";

/** Hash routing (#/explorer) keeps the built app servable as static files with no server rewrites. */
export function routeFromHash(hash: string): Route {
  const name = hash.replace(/^#\/?/, "");
  return name === "system" || name === "about" ? name : "explorer";
}

export function App() {
  const [route, setRoute] = useState<Route>(() => routeFromHash(window.location.hash));

  useEffect(() => {
    const onChange = () => setRoute(routeFromHash(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  return (
    <AppShell route={route}>
      {route === "explorer" ? <ExplorerPage /> : null}
      {route === "system" ? <SystemPage /> : null}
      {route === "about" ? <AboutPage /> : null}
    </AppShell>
  );
}
