// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import type { ReactNode } from "react";

export type Route = "explorer" | "foundry" | "engines" | "system" | "about";

// Only sections that exist are listed. Later sections appear when they are built.
const NAV: { route: Route; label: string; glyph: string }[] = [
  { route: "explorer", label: "Explorer", glyph: "♞" },
  { route: "foundry", label: "Position Foundry", glyph: "▦" },
  { route: "engines", label: "Engines", glyph: "⚙" },
  { route: "system", label: "System", glyph: "◉" },
  { route: "about", label: "About", glyph: "ⓘ" },
];

export const FOOTER = "Chess MythLab | Created and maintained by Sumit Suman";
export const COPYRIGHT = "Copyright © 2026 Sumit Suman. All rights reserved.";

export function AppShell({ route, children }: { route: Route; children: ReactNode }) {
  return (
    <div className="shell">
      <nav className="rail" aria-label="Main">
        <a className="rail__brand" href="#/explorer" aria-label="Chess MythLab home">
          <span className="wordmark">
            Chess <em>Myth</em>Lab
          </span>
        </a>
        <ul className="rail__items">
          {NAV.map((item) => (
            <li key={item.route}>
              <a
                href={`#/${item.route}`}
                aria-label={item.label}
                className={`rail__link${route === item.route ? " rail__link--active" : ""}`}
                aria-current={route === item.route ? "page" : undefined}
              >
                <span className="rail__glyph" aria-hidden="true">
                  {item.glyph}
                </span>
                <span className="rail__label">{item.label}</span>
              </a>
            </li>
          ))}
        </ul>
      </nav>
      <main className="main">{children}</main>
      <footer className="footer">
        <span>{FOOTER}</span>
        <span>{COPYRIGHT}</span>
      </footer>
    </div>
  );
}
