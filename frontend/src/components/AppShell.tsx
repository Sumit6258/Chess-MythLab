// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import type { ReactNode } from "react";

import { api } from "../services/api";
import { useSession } from "../services/session";

export type Route = "explorer" | "foundry" | "experiments" | "engines" | "system" | "about" | "account" | "privacy";

// Only sections that exist are listed. Later sections appear when they are built.
const NAV: { route: Route; label: string; glyph: string; localOnly?: boolean }[] = [
  { route: "explorer", label: "Explorer", glyph: "♞" },
  { route: "foundry", label: "Position Foundry", glyph: "▦" },
  { route: "experiments", label: "Experiments", glyph: "⚗" },
  { route: "engines", label: "Engines", glyph: "⚙" },
  { route: "system", label: "System", glyph: "◉", localOnly: true },
  { route: "about", label: "About", glyph: "ⓘ" },
];

export const FOOTER = "Chess MythLab | Created and maintained by Sumit Suman";
export const COPYRIGHT = "Copyright © 2026 Sumit Suman. All rights reserved.";

function AccountArea({ route }: { route: Route }) {
  const { info, isPublic, signedIn } = useSession();
  if (!isPublic) return null;
  if (signedIn && info?.user) {
    return (
      <a
        className={`rail__account${route === "account" ? " rail__link--active" : ""}`}
        href="#/account"
        aria-current={route === "account" ? "page" : undefined}
      >
        <span className="rail__glyph" aria-hidden="true">
          ◐
        </span>
        <span className="rail__label">{info.user.login}</span>
      </a>
    );
  }
  if (!info?.sign_in_available) return null;
  const back = window.location.hash ? `/${window.location.hash}` : "/#/explorer";
  return (
    <a className="rail__account" href={api.signInUrl(back)}>
      <span className="rail__glyph" aria-hidden="true">
        ◑
      </span>
      <span className="rail__label">Sign in with GitHub</span>
    </a>
  );
}

export function AppShell({ route, children }: { route: Route; children: ReactNode }) {
  const { isPublic } = useSession();
  const items = NAV.filter((item) => !(item.localOnly && isPublic));
  return (
    <div className="shell">
      <nav className="rail" aria-label="Main">
        <a className="rail__brand" href="#/explorer" aria-label="Chess MythLab home">
          <span className="wordmark">
            Chess <em>Myth</em>Lab
          </span>
        </a>
        <ul className="rail__items">
          {items.map((item) => (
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
        <AccountArea route={route} />
      </nav>
      <main className="main">{children}</main>
      <footer className="footer">
        <span>{FOOTER}</span>
        {isPublic ? (
          <a className="footer__link" href="#/privacy">
            Privacy
          </a>
        ) : null}
        <span>{COPYRIGHT}</span>
      </footer>
    </div>
  );
}
