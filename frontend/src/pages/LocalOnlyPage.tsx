// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Shown on the public static site for pages that exist only in the local
// research lab (engines, system status, accounts), so an old link explains
// itself instead of failing.

const PAGES = {
  engines: {
    title: "Engines",
    body: "Engines are installed and configured by the administrator of the local research lab, which runs every engine measurement.",
  },
  system: {
    title: "Lab status",
    body: "Storage, background jobs and diagnostics belong to the local research lab and are shown there.",
  },
  account: {
    title: "Account",
    body: "This site has no accounts and stores nothing about visitors. The analysis board works without signing in.",
  },
} as const;

export function LocalOnlyPage({ page }: { page: keyof typeof PAGES }) {
  const { title, body } = PAGES[page];
  return (
    <div className="page">
      <header className="page__header">
        <h1 className="page__title">{title}</h1>
      </header>
      <div className="card intro">
        <p>{body}</p>
        <p className="small">
          <a href="#/explorer">Open the analysis board</a> or <a href="#/experiments">read published experiments</a>.
        </p>
      </div>
    </div>
  );
}
