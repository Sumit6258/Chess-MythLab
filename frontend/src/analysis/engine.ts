// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// The browser engine: Stockfish compiled to WebAssembly, running in its own Web
// Worker so analysis never blocks the page. This module talks to it in UCI
// text only; the engine is a separate program served unmodified from /engine/
// (see engine/NOTICE.txt and docs/legal/THIRD_PARTY_AUDIT.md).
//
// One search runs at a time. Every search has a watchdog: if the engine does
// not answer within its time limit plus a grace period it is told to stop, and
// if it still does not answer the worker is terminated. Cancelling works the
// same way, so a cancelled review always releases the engine's CPU.

import manifest from "../../engine/engine.json";
import { type InfoLine, type Score, mergeInfo, parseBestMove, parseInfo } from "./uci";

/** The part of the Worker interface the engine needs, so tests can supply a fake. */
export interface WorkerLike {
  postMessage(message: string): void;
  terminate(): void;
  onmessage: ((event: { data: unknown }) => void) | null;
  onerror: ((event: { message?: string }) => void) | null;
}

export type WorkerFactory = () => WorkerLike;

export type EngineErrorCode = "unavailable" | "start_timeout" | "crashed" | "no_response";

export class EngineError extends Error {
  readonly code: EngineErrorCode;

  constructor(code: EngineErrorCode, message: string) {
    super(message);
    this.name = "EngineError";
    this.code = code;
  }
}

export interface SearchLimits {
  depth: number;
  movetimeMs: number;
  multipv: number;
}

/** A position given as its start and the moves since, so the engine sees repetitions. */
export interface SearchPosition {
  startFen: string;
  moves: string[];
}

export interface EngineLine {
  multipv: number;
  depth: number;
  score: Score;
  pv: string[];
}

export interface SearchResult {
  bestMove: string | null;
  depth: number;
  lines: EngineLine[];
}

export const ENGINE_NAME = manifest.engine;
export const ENGINE_VERSION = manifest.version;
const ENGINE_FILES = manifest.files as Record<string, { sha256: string; bytes: number }>;
/** Download size of the loader and the WebAssembly file, shown before the first review. */
export const ENGINE_DOWNLOAD_BYTES = Object.entries(ENGINE_FILES)
  .filter(([name]) => name.endsWith(".js") || name.endsWith(".wasm"))
  .reduce((total, [, file]) => total + file.bytes, 0);

export function engineUrl(base: string = import.meta.env.BASE_URL || "/"): string {
  return `${base.endsWith("/") ? base : `${base}/`}engine/${manifest.loader}`;
}

export function engineFiles(): string[] {
  return Object.keys(ENGINE_FILES);
}

/** Whether this browser can run the engine at all. */
export function browserCanRunEngine(): boolean {
  return typeof Worker !== "undefined" && typeof WebAssembly === "object";
}

export function browserWorkerFactory(url: string = engineUrl()): WorkerFactory {
  return () => new Worker(url) as unknown as WorkerLike;
}

function abortError(): DOMException {
  return new DOMException("The analysis was cancelled.", "AbortError");
}

interface Pending {
  /** Called with every line the engine prints; returns true once the wait is over. */
  onLine: (line: string) => boolean;
  fail: (error: Error) => void;
}

export interface EngineOptions {
  hashMb: number;
  startTimeoutMs?: number;
  /** Extra time after a search's limit before the engine is told to stop. */
  graceMs?: number;
  /** Time allowed to answer "stop" before the worker is terminated. */
  stopTimeoutMs?: number;
}

export class UciEngine {
  private worker: WorkerLike | null = null;
  private pending: Pending | null = null;
  private starting: Promise<string> | null = null;
  private multipv = 1;
  private queue: Promise<unknown> = Promise.resolve();
  private readonly options: Required<EngineOptions>;
  name = "";

  constructor(
    private readonly factory: WorkerFactory,
    options: EngineOptions,
  ) {
    this.options = { startTimeoutMs: 30_000, graceMs: 4_000, stopTimeoutMs: 2_000, ...options };
  }

  get running(): boolean {
    return this.worker !== null;
  }

  /** Start the worker and complete the UCI handshake. Safe to call more than once. */
  start(): Promise<string> {
    if (this.starting) return this.starting;
    this.starting = this.handshake().catch((error: unknown) => {
      this.kill();
      throw error;
    });
    return this.starting;
  }

  private async handshake(): Promise<string> {
    let worker: WorkerLike;
    try {
      worker = this.factory();
    } catch (error) {
      throw new EngineError("unavailable", `The engine could not be started: ${(error as Error).message}`);
    }
    this.worker = worker;
    worker.onmessage = (event) => {
      for (const line of String(event.data).split("\n")) {
        if (line && this.pending?.onLine(line)) this.pending = null;
      }
    };
    worker.onerror = (event) => {
      const pending = this.pending;
      this.pending = null;
      this.kill();
      pending?.fail(new EngineError("crashed", `The engine stopped with an error${event.message ? `: ${event.message}` : "."}`));
    };

    let name = "Stockfish";
    await this.waitFor(
      "uci",
      (line) => {
        if (line.startsWith("id name ")) name = line.slice("id name ".length);
        return line === "uciok";
      },
      this.options.startTimeoutMs,
      "start_timeout",
    );
    this.send(`setoption name Hash value ${this.options.hashMb}`);
    this.send("setoption name MultiPV value 1");
    this.multipv = 1;
    await this.ready(this.options.startTimeoutMs);
    this.name = name;
    return name;
  }

  private send(command: string): void {
    this.worker?.postMessage(command);
  }

  private ready(timeoutMs: number): Promise<void> {
    return this.waitFor("isready", (line) => line === "readyok", timeoutMs, "no_response");
  }

  /** Send a command and wait until onLine says the answer is complete. */
  private waitFor(
    command: string,
    onLine: (line: string) => boolean,
    timeoutMs: number,
    code: EngineErrorCode,
  ): Promise<void> {
    return new Promise<void>((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending = null;
        this.kill();
        reject(new EngineError(code, code === "start_timeout" ? "The engine took too long to start." : "The engine stopped responding."));
      }, timeoutMs);
      this.pending = {
        onLine: (line) => {
          if (!onLine(line)) return false;
          clearTimeout(timer);
          resolve();
          return true;
        },
        fail: (error) => {
          clearTimeout(timer);
          reject(error);
        },
      };
      this.send(command);
    });
  }

  /** Tell the engine that the next searches belong to a different game. */
  newGame(): Promise<void> {
    return this.enqueue(async () => {
      await this.start();
      this.send("ucinewgame");
      await this.ready(this.options.startTimeoutMs);
    });
  }

  /**
   * Playing strength for practice games: Stockfish's "Skill Level", 0 (weakest)
   * to 20 (full strength). Only this option is exposed; values are clamped to
   * whole numbers in range, so no arbitrary command reaches the engine.
   */
  setSkillLevel(level: number): Promise<void> {
    const value = Math.max(0, Math.min(20, Math.round(Number.isFinite(level) ? level : 20)));
    return this.enqueue(async () => {
      await this.start();
      this.send(`setoption name Skill Level value ${value}`);
      await this.ready(this.options.startTimeoutMs);
    });
  }

  /** Search one position. Searches are queued so only one runs at a time. */
  search(position: SearchPosition, limits: SearchLimits, signal?: AbortSignal): Promise<SearchResult> {
    return this.enqueue(() => this.runSearch(position, limits, signal));
  }

  private enqueue<T>(task: () => Promise<T>): Promise<T> {
    const next = this.queue.then(task, task);
    this.queue = next.catch(() => undefined);
    return next;
  }

  private async runSearch(position: SearchPosition, limits: SearchLimits, signal?: AbortSignal): Promise<SearchResult> {
    if (signal?.aborted) throw abortError();
    await this.start();
    if (limits.multipv !== this.multipv) {
      this.send(`setoption name MultiPV value ${limits.multipv}`);
      this.multipv = limits.multipv;
      await this.ready(this.options.startTimeoutMs);
    }
    if (signal?.aborted) throw abortError();

    const lines = new Map<number, InfoLine>();
    const moves = position.moves.length ? ` moves ${position.moves.join(" ")}` : "";
    this.send(`position fen ${position.startFen}${moves}`);

    return new Promise<SearchResult>((resolve, reject) => {
      let stopTimer: ReturnType<typeof setTimeout> | undefined;
      let cancelled = false;
      const cleanup = () => {
        clearTimeout(watchdog);
        clearTimeout(stopTimer);
        signal?.removeEventListener("abort", onAbort);
      };
      // Ask the engine to stop; terminate it if it does not answer in time.
      const stop = (onGiveUp: () => void) => {
        this.send("stop");
        stopTimer = setTimeout(() => {
          this.pending = null;
          cleanup();
          this.kill();
          onGiveUp();
        }, this.options.stopTimeoutMs);
      };
      const watchdog = setTimeout(
        () => stop(() => reject(new EngineError("no_response", "The engine stopped responding during a search."))),
        limits.movetimeMs + this.options.graceMs,
      );
      const onAbort = () => {
        cancelled = true;
        clearTimeout(watchdog);
        stop(() => reject(abortError()));
      };
      signal?.addEventListener("abort", onAbort, { once: true });

      this.pending = {
        onLine: (line) => {
          const info = parseInfo(line);
          if (info) {
            mergeInfo(lines, info);
            return false;
          }
          const best = parseBestMove(line);
          if (!best) return false;
          cleanup();
          if (cancelled) {
            reject(abortError());
            return true;
          }
          const ordered = [...lines.values()]
            .sort((a, b) => a.multipv - b.multipv)
            .map(({ multipv, depth, score, pv }) => ({ multipv, depth, score, pv }));
          resolve({ bestMove: best.move, depth: Math.max(0, ...ordered.map((l) => l.depth)), lines: ordered });
          return true;
        },
        fail: (error) => {
          cleanup();
          reject(error);
        },
      };
      this.send(`go depth ${limits.depth} movetime ${limits.movetimeMs}`);
    });
  }

  private kill(): void {
    const worker = this.worker;
    this.worker = null;
    this.starting = null;
    if (worker) {
      worker.onmessage = null;
      worker.onerror = null;
      worker.terminate();
    }
  }

  /** Stop the engine and release its memory. A later search starts a new worker. */
  dispose(): void {
    const pending = this.pending;
    this.pending = null;
    this.send("quit");
    this.kill();
    pending?.fail(abortError());
  }
}
