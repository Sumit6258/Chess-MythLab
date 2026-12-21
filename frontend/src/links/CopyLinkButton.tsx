// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// "Copy link": puts a Chess MythLab link on the clipboard. When the browser
// blocks the clipboard, the link is shown selected so it can be copied by hand.
// The link holds only what the page needs (a position, moves or a puzzle ID).

import { useRef, useState } from "react";

import { shareUrl } from "./gameLinks";

interface Props {
  /** A hash route such as #/explorer?fen=... */
  route: string;
  label?: string;
}

export function CopyLinkButton({ route, label = "Copy link" }: Props) {
  const [state, setState] = useState<"idle" | "copied" | "manual">("idle");
  const field = useRef<HTMLInputElement | null>(null);
  const url = shareUrl(route);

  const copy = async () => {
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(url);
        setState("copied");
        return;
      }
    } catch {
      // Fall through to showing the link.
    }
    setState("manual");
    window.setTimeout(() => field.current?.select(), 0);
  };

  return (
    <span className="copy-link">
      <button type="button" className="button" onClick={() => void copy()}>
        {state === "copied" ? "Link copied" : label}
      </button>
      {state === "manual" ? (
        <input
          ref={field}
          className="input mono copy-link__field"
          readOnly
          value={url}
          aria-label="Link to copy"
          onFocus={(e) => e.currentTarget.select()}
        />
      ) : null}
      <span className="sr-only" role="status">
        {state === "copied"
          ? "Link copied to the clipboard."
          : state === "manual"
            ? "The link is selected for copying."
            : ""}
      </span>
    </span>
  );
}
