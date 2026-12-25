// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { type ReactNode, useEffect, useState } from "react";

import { api } from "../services/api";
import { useSession } from "../services/session";
import { ThemeToggle } from "../theme/ThemeToggle";

export type Route =
  | "home"
  | "explorer"
  | "practice"
  | "puzzles"
  | "progress"
  | "learn"
  | "foundry"
  | "experiments"
  | "engines"
  | "system"
  | "about"
  | "account"
  | "privacy";

interface NavItem {
  route: Route;
  label: string;
  glyph: string;
  /** Hidden on public servers (administrative pages). */
  localOnly?: boolean;
  /** Hidden on the public static site, which has no backend to configure. */
  needsBackend?: boolean;
}

// Only sections that work are listed; later sections appear when they are built.
// Route names stay stable (old links keep working); the labels describe what a
// visitor does there, not how the lab is built.
export const NAV_GROUPS: { heading: string | null; items: NavItem[] }[] = [
  {
    heading: null,
    items: [
      { route: "home", label: "Home", glyph: "⌂" },
      { route: "explorer", label: "Analysis board", glyph: "♞" },
      { route: "practice", label: "Practice", glyph: "♟" },
      { route: "puzzles", label: "Puzzles", glyph: "♜" },
      { route: "progress", label: "Progress", glyph: "♛" },
      { route: "learn", label: "Learn", glyph: "♞" },
    ],
  },
  {
    heading: "Research lab",
    items: [
      { route: "foundry", label: "Explore data", glyph: "▦" },
      { route: "experiments", label: "Experiments", glyph: "⚗" },
    ],
  },
  {
    heading: "Lab settings",
    items: [
      { route: "engines", label: "Engines", glyph: "⚙", needsBackend: true },
      { route: "system", label: "System status", glyph: "◉", localOnly: true, needsBackend: true },
    ],
  },
  { heading: null, items: [{ route: "about", label: "About", glyph: "ⓘ" }] },
];

export const FOOTER = "Chess MythLab | Created and maintained by Sumit Suman";
export const COPYRIGHT = "Copyright © 2026 Sumit Suman. All rights reserved.";

function AccountArea({ route }: { route: Route }) {
  const { info, isPublic, signedIn, isStatic } = useSession();
  if (!isPublic || isStatic) return null;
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
  const back = window.location.hash ? `/${window.location.hash}` : "/#/home";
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
  const { isPublic, isStatic } = useSession();
  const [open, setOpen] = useState(false);

  // A new page closes the phone menu; Escape closes it too.
  useEffect(() => setOpen(false), [route]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <div className="shell">
      <nav className={`rail${open ? " rail--open" : ""}`} aria-label="Main">
        <div className="rail__bar">
          <a className="rail__brand" href="#/home" aria-label="Chess MythLab home">
            <span className="wordmark">
              Chess <em>Myth</em>Lab
            </span>
          </a>
          <ThemeToggle />
          <button
            type="button"
            className="rail__toggle"
            aria-expanded={open}
            aria-controls="main-menu"
            onClick={() => setOpen((o) => !o)}
          >
            {open ? "Close" : "Menu"}
          </button>
        </div>
        <div className="rail__menu" id="main-menu">
          {NAV_GROUPS.map((group, index) => {
            const items = group.items.filter(
              (item) => !(item.localOnly && isPublic) && !(item.needsBackend && isStatic),
            );
            if (items.length === 0) return null;
            return (
              <div className="rail__group" key={group.heading ?? `group-${index}`}>
                {group.heading ? <p className="rail__heading">{group.heading}</p> : null}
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
              </div>
            );
          })}
          <AccountArea route={route} />
        </div>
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
