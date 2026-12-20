// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Optional support for the project: the owner's public Solana receiving
// address, a QR code holding only that address, and a copy button. Nothing is
// requested, no wallet is contacted and no amount is suggested. The QR code is
// drawn in the browser; the library loads only when this dialog opens.

import { useEffect, useRef, useState } from "react";

import { Modal } from "../components/Modal";
import { SUPPORT_ADDRESS, SUPPORT_NETWORK } from "./address";

/** The QR code of ``text`` as an SVG path of dark modules (error correction M, quiet zone 4). */
export async function qrPath(text: string): Promise<{ path: string; size: number }> {
  const { default: qrcode } = await import("qrcode-generator");
  const code = qrcode(0, "M");
  code.addData(text, "Byte");
  code.make();
  const count = code.getModuleCount();
  const quiet = 4;
  let path = "";
  for (let row = 0; row < count; row += 1) {
    for (let col = 0; col < count; col += 1) {
      if (code.isDark(row, col)) path += `M${col + quiet},${row + quiet}h1v1h-1z`;
    }
  }
  return { path, size: count + quiet * 2 };
}

function QrCode({ text }: { text: string }) {
  const [qr, setQr] = useState<{ path: string; size: number } | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    qrPath(text)
      .then((value) => live && setQr(value))
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [text]);
  if (failed) return <p className="small muted">The QR code could not be drawn; the address above is complete.</p>;
  if (!qr) return <div className="support__qr support__qr--loading" aria-hidden="true" />;
  return (
    <svg
      className="support__qr"
      viewBox={`0 0 ${qr.size} ${qr.size}`}
      role="img"
      aria-label={`QR code of the Solana address ${text}`}
      shapeRendering="crispEdges"
    >
      <rect width={qr.size} height={qr.size} fill="#ffffff" />
      <path d={qr.path} fill="#000000" />
    </svg>
  );
}

async function copyText(text: string, fallback: HTMLElement | null): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall through to selecting the text.
  }
  if (!fallback) return false;
  window.getSelection()?.selectAllChildren(fallback);
  try {
    return document.execCommand?.("copy") ?? false;
  } catch {
    return false;
  }
}

export function SupportDialog({ onClose }: { onClose: () => void }) {
  const field = useRef<HTMLParagraphElement | null>(null);
  const [status, setStatus] = useState<"idle" | "copied" | "select">("idle");

  const copy = async () => {
    setStatus((await copyText(SUPPORT_ADDRESS, field.current)) ? "copied" : "select");
  };

  return (
    <Modal
      title="Support Chess MythLab"
      onClose={onClose}
      footer={
        <button type="button" className="button" onClick={onClose}>
          Close
        </button>
      }
    >
      <p>
        Chess MythLab is free to use, with no accounts, limits or paywalls. Contributions help fund its continued
        development and research. Support is entirely optional, and every feature stays free either way.
      </p>
      <p className="support__network">
        <span className="support__term">Network</span> {SUPPORT_NETWORK}
      </p>
      <p className="support__term" id="support-address-label">
        Public receiving address
      </p>
      <div className="support__address">
        <p className="support__value mono" ref={field} aria-labelledby="support-address-label" translate="no">
          {SUPPORT_ADDRESS}
        </p>
        <button type="button" className="button button--primary support__copy" onClick={() => void copy()}>
          <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false">
            <rect x="8.5" y="8.5" width="11" height="11" rx="1.5" fill="none" stroke="currentColor" strokeWidth="2" />
            <path
              d="M15.5 5.5v-1A1.5 1.5 0 0 0 14 3H5a1.5 1.5 0 0 0-1.5 1.5V14A1.5 1.5 0 0 0 5 15.5h1"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            />
          </svg>
          {status === "copied" ? "Copied" : "Copy address"}
        </button>
      </div>
      <p className="small support__status" role="status" aria-live="polite">
        {status === "copied"
          ? "Address copied."
          : status === "select"
            ? "Copying is blocked here; the address is selected for copying by hand."
            : ""}
      </p>
      <div className="support__scan">
        <QrCode text={SUPPORT_ADDRESS} />
        <p className="small muted">
          Scan with a Solana wallet app. The code contains only this address, with no amount. Send only on the Solana
          network.
        </p>
      </div>
      <p className="support__thanks">Thank you for supporting independent chess research.</p>
    </Modal>
  );
}
