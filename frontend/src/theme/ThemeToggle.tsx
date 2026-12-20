// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The header's theme switch: a white pawn in the dark theme, a black pawn in the
// light theme. The pawn is drawn here (no icon font or image request).

import { useTheme } from "./theme";

// A Staunton pawn: head, collar, flared body and base. The outline layer is
// painted first and the fill layer over it, so the parts join without seams.
const PAWN_PARTS = [
  <circle key="head" cx="12" cy="5.6" r="3.1" />,
  <rect key="collar" x="8.1" y="8.5" width="7.8" height="1.9" rx="0.95" />,
  <path key="body" d="M9.7 10.2C9.7 13.6 8.6 16.3 6.9 18.4h10.2c-1.7-2.1-2.8-4.8-2.8-8.2Z" />,
  <rect key="base" x="5.3" y="18" width="13.4" height="3.2" rx="1.1" />,
];

export function PawnIcon({ colour }: { colour: "white" | "black" }) {
  return (
    <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true" focusable="false" className={`pawn pawn--${colour}`}>
      <g className="pawn__edge">{PAWN_PARTS}</g>
      <g className="pawn__fill">{PAWN_PARTS}</g>
    </svg>
  );
}

export function ThemeToggle() {
  const [theme, setTheme] = useTheme();
  const next = theme === "dark" ? "light" : "dark";
  const label = `Switch to the ${next} theme`;
  return (
    <button type="button" className="theme-toggle" aria-label={label} title={label} onClick={() => setTheme(next)}>
      <PawnIcon colour={theme === "dark" ? "white" : "black"} />
    </button>
  );
}
