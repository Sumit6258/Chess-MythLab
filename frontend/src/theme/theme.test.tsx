// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The colour theme: the header switch, the saved choice, the script that
// applies it before the first paint, and the tokens both themes define.

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { AppShell } from "../components/AppShell";
import { THEME_KEY, applyTheme, currentTheme } from "./theme";
import { ThemeToggle } from "./ThemeToggle";

const root = document.documentElement;
const read = (path: string) => readFileSync(resolve(__dirname, path), "utf8");

afterEach(() => {
  cleanup();
  root.removeAttribute("data-theme");
  window.localStorage.clear();
});

describe("theme switch", () => {
  it("starts dark with a white pawn and switches to light with a black pawn", () => {
    render(<ThemeToggle />);
    const toggle = screen.getByRole("button", { name: "Switch to the light theme" });
    expect(toggle.querySelector(".pawn--white")).not.toBeNull();
    expect(currentTheme()).toBe("dark");

    fireEvent.click(toggle);
    expect(root.getAttribute("data-theme")).toBe("light");
    expect(window.localStorage.getItem(THEME_KEY)).toBe("light");
    const back = screen.getByRole("button", { name: "Switch to the dark theme" });
    expect(back.querySelector(".pawn--black")).not.toBeNull();
    expect(back.querySelector(".pawn--white")).toBeNull();

    fireEvent.click(back);
    expect(root.hasAttribute("data-theme")).toBe(false);
    expect(window.localStorage.getItem(THEME_KEY)).toBeNull();
    expect(screen.getByRole("button", { name: "Switch to the light theme" })).toBeTruthy();
  });

  it("is a real button in the header, before the menu, with a visible label for hover", () => {
    render(
      <AppShell route="home">
        <p>page</p>
      </AppShell>,
    );
    const toggle = screen.getByRole("button", { name: "Switch to the light theme" });
    expect(toggle.tagName).toBe("BUTTON");
    expect(toggle.getAttribute("title")).toBe("Switch to the light theme");
    expect(toggle.closest(".rail__bar")).not.toBeNull();
    const svg = toggle.querySelector("svg");
    expect(svg?.getAttribute("aria-hidden")).toBe("true");
  });

  it("follows a change made in another tab", () => {
    render(<ThemeToggle />);
    act(() => {
      window.localStorage.setItem(THEME_KEY, "light");
      window.dispatchEvent(new StorageEvent("storage", { key: THEME_KEY, newValue: "light" }));
    });
    expect(currentTheme()).toBe("light");
    expect(screen.getByRole("button", { name: "Switch to the dark theme" })).toBeTruthy();
  });

  it("still switches when storage is blocked", () => {
    const original = Storage.prototype.setItem;
    Storage.prototype.setItem = () => {
      throw new Error("blocked");
    };
    try {
      expect(() => applyTheme("light")).not.toThrow();
      expect(currentTheme()).toBe("light");
    } finally {
      Storage.prototype.setItem = original;
    }
  });
});

describe("theme before the first paint", () => {
  const boot = read("../../public/theme-boot.js");

  it("applies a saved light theme, and nothing otherwise", () => {
    window.localStorage.setItem(THEME_KEY, "light");
    new Function(boot)();
    expect(root.getAttribute("data-theme")).toBe("light");
    root.removeAttribute("data-theme");
    window.localStorage.setItem(THEME_KEY, "sepia");
    new Function(boot)();
    expect(root.hasAttribute("data-theme")).toBe(false);
  });

  it("is a same-origin script loaded from index.html, as the CSP allows no inline scripts", () => {
    const html = read("../../index.html");
    expect(html).toContain('<script src="/theme-boot.js"></script>');
    expect(html).toMatch(/<meta name="color-scheme" content="dark light"/);
    expect(boot).toContain(`"${THEME_KEY}"`);
  });
});

describe("theme tokens", () => {
  const tokens = read("../styles/tokens.css");
  const block = (selector: string) => {
    const start = tokens.indexOf(`${selector} {`);
    return tokens.slice(start, tokens.indexOf("}", start));
  };

  it("redefines every surface, text, evidence and chart colour for the light theme", () => {
    const light = block(':root[data-theme="light"]');
    for (const name of [
      "--ink-950",
      "--graphite-800",
      "--ivory-100",
      "--slate-400",
      "--teal-400",
      "--evidence-supported",
      "--evidence-contradicted",
      "--viz-confidence",
      "--viz-credible",
      "--error",
      "--eval-white-area",
      "--review-blunder",
      "--backdrop",
    ]) {
      expect(light, name).toContain(`${name}:`);
    }
    expect(light).toContain("color-scheme: light");
  });

  it("keeps the colours of the pieces' sides and the board the same in both themes", () => {
    const light = block(':root[data-theme="light"]');
    for (const name of ["--side-white", "--side-black", "--board-light", "--board-dark"]) {
      expect(light, name).not.toContain(`${name}:`);
      expect(block(":root"), name).toContain(`${name}:`);
    }
  });
});
