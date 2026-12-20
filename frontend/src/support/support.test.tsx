// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The optional Support dialog on the About page, and the modal it uses. The
// address is pinned here: a change to it must be deliberate.

import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import qrcode from "qrcode-generator";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Modal } from "../components/Modal";
import { AboutPage } from "../pages/AboutPage";
import { SUPPORT_ADDRESS, SUPPORT_NETWORK, base58Decode } from "./address";
import { SupportDialog, qrPath } from "./SupportDialog";

const ADDRESS = "DAYAXFizQ7qGLawez3NfKedaHQ8wSvQPwEzpyxWgv7BE";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("support address", () => {
  it("is the existing Solana receiving address, unchanged", () => {
    expect(SUPPORT_ADDRESS).toBe(ADDRESS);
    expect(SUPPORT_NETWORK).toBe("Solana (SOL)");
    // A Solana address is a 32-byte public key written in base58.
    expect(base58Decode(SUPPORT_ADDRESS)?.length).toBe(32);
    expect(base58Decode("0OIl")).toBeNull();
    expect(base58Decode("11")).toEqual(new Uint8Array([0, 0]));
  });

  it("is encoded in the QR code on its own, with no amount or payment link", async () => {
    const { path, size } = await qrPath(SUPPORT_ADDRESS);
    const code = qrcode(0, "M");
    code.addData(ADDRESS, "Byte");
    code.make();
    expect(size).toBe(code.getModuleCount() + 8);
    let dark = 0;
    for (let r = 0; r < code.getModuleCount(); r += 1) {
      for (let c = 0; c < code.getModuleCount(); c += 1) if (code.isDark(r, c)) dark += 1;
    }
    expect(path.split("M").length - 1).toBe(dark);
    const withScheme = await qrPath(`solana:${ADDRESS}`);
    expect(withScheme.path).not.toBe(path);
  });
});

describe("support dialog", () => {
  it("is a small link at the very bottom of the About page", () => {
    const { container } = render(<AboutPage />);
    const link = screen.getByRole("button", { name: "Support" });
    expect(link.className).toContain("link-button");
    const page = container.firstElementChild as HTMLElement;
    expect(page.lastElementChild?.contains(link)).toBe(true);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("opens from the About page and shows the network, the address and the QR code", async () => {
    render(<AboutPage />);
    fireEvent.click(screen.getByRole("button", { name: "Support" }));
    const dialog = screen.getByRole("dialog", { name: "Support Chess MythLab" });
    expect(dialog.textContent).toContain("Solana (SOL)");
    expect(dialog.textContent).toContain("Support is entirely optional");
    expect(dialog.textContent).toContain("every feature stays free");
    expect(screen.getByLabelText("Public receiving address").textContent).toBe(ADDRESS);
    // The whole address is shown, and first focus goes to the copy button rather than selecting text.
    expect(document.activeElement).toBe(screen.getByRole("button", { name: /Copy address/ }));
    const qr = await screen.findByRole("img", { name: `QR code of the Solana address ${ADDRESS}` });
    expect(qr.querySelector("path")?.getAttribute("d")).toBe((await qrPath(ADDRESS)).path);
  });

  it("copies the address and confirms it", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    render(<SupportDialog onClose={() => undefined} />);
    fireEvent.click(screen.getByRole("button", { name: /Copy address/ }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(ADDRESS));
    expect(await screen.findByText("Address copied.")).toBeTruthy();
    expect(screen.getByRole("button", { name: /Copied/ })).toBeTruthy();
  });

  it("selects the address for copying by hand when the clipboard is blocked", async () => {
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText: vi.fn().mockRejectedValue(new Error("no")) } });
    document.execCommand = vi.fn().mockReturnValue(false);
    render(<SupportDialog onClose={() => undefined} />);
    fireEvent.click(screen.getByRole("button", { name: /Copy address/ }));
    expect(await screen.findByText(/selected for copying by hand/)).toBeTruthy();
    expect(window.getSelection()?.toString()).toBe(ADDRESS);
  });

  it("asks for nothing: no wallet connection, no requests, no amounts", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    render(<SupportDialog onClose={() => undefined} />);
    await screen.findByRole("img", { name: /QR code/ });
    const dialog = screen.getByRole("dialog");
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(dialog.querySelectorAll("a").length).toBe(0);
    expect(dialog.textContent).not.toMatch(/connect|wallet connect|amount:|donate now/i);
    expect(dialog.textContent).toContain("no amount");
    expect(screen.getAllByRole("button").map((b) => b.textContent?.trim())).toEqual(["Copy address", "Close"]);
  });
});

describe("modal", () => {
  it("moves focus in, keeps Tab inside, closes on Escape and returns focus", () => {
    const onClose = vi.fn();
    const opener = document.createElement("button");
    document.body.append(opener);
    opener.focus();
    const { unmount } = render(
      <Modal title="Test" onClose={onClose} footer={<button type="button">Last</button>}>
        <button type="button">First</button>
      </Modal>,
    );
    const first = screen.getByRole("button", { name: "First" });
    const last = screen.getByRole("button", { name: "Last" });
    expect(document.activeElement).toBe(first);
    expect(document.body.style.overflow).toBe("hidden");

    last.focus();
    fireEvent.keyDown(document, { key: "Tab" });
    expect(document.activeElement).toBe(first);
    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(last);

    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
    unmount();
    expect(document.activeElement).toBe(opener);
    expect(document.body.style.overflow).toBe("");
    opener.remove();
  });

  it("closes when the backdrop is clicked, not the panel", () => {
    const onClose = vi.fn();
    render(
      <Modal title="Test" onClose={onClose}>
        <p>Body</p>
      </Modal>,
    );
    fireEvent.mouseDown(screen.getByText("Body"));
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.mouseDown(document.querySelector(".modal") as Element);
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("dialog", { name: "Test" }).getAttribute("aria-modal")).toBe("true");
  });
});
