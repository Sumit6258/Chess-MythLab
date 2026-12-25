// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Chess, type Move, type Square as CjsSquare } from 'chess.js';
import Board from './Board';
import { bare, centreDistance, collectTargets, parsePlacement, sideToMove } from './logic';
import type { ChoiceStep, CollectStep, DemoStep, MoveStep, PlayStep, ReadStep, Step, TapStep } from './types';

// One component per step kind. Each step calls onMistake() for every wrong
// try and onComplete() once solved; the lesson shell shows "Continue".

export interface StepProps {
  onMistake: () => void;
  onComplete: () => void;
  renderPiece?: (piece: string) => ReactNode;
}

type Tone = 'info' | 'good' | 'bad';
interface Msg {
  tone: Tone;
  text: string;
}

export function Feedback({ msg }: { msg: Msg | null }) {
  if (!msg) return <div className="cc-feedback cc-feedback-empty" aria-live="polite" />;
  return (
    <div className={'cc-feedback cc-feedback-' + msg.tone} aria-live="polite">
      {msg.tone === 'good' && <strong>Correct. </strong>}
      {msg.text}
    </div>
  );
}

function useTimers() {
  const ids = useRef<number[]>([]);
  useEffect(() => () => ids.current.forEach((id) => window.clearTimeout(id)), []);
  return (fn: () => void, ms: number) => {
    ids.current.push(window.setTimeout(fn, ms));
  };
}

function kingInCheck(game: Chess): string | null {
  if (!game.inCheck()) return null;
  const turn = game.turn();
  for (const row of game.board()) for (const p of row) if (p && p.type === 'k' && p.color === turn) return p.square;
  return null;
}

const opposite = (c: 'w' | 'b'): 'w' | 'b' => (c === 'w' ? 'b' : 'w');

/** Legal target squares, plus the rook square for castling (click king onto rook). */
function chessTargets(game: Chess, from: string): string[] {
  const moves = game.moves({ square: from as CjsSquare, verbose: true }) as Move[];
  const out = new Set<string>();
  for (const m of moves) {
    out.add(m.to);
    if (m.flags.includes('k')) out.add('h' + (m.color === 'w' ? '1' : '8'));
    if (m.flags.includes('q')) out.add('a' + (m.color === 'w' ? '1' : '8'));
  }
  return [...out];
}

/** Resolve a from/to pair to a chess.js move input (castling on rook, promotion). */
function resolve(game: Chess, from: string, to: string): { from: string; to: string; needsPromo: boolean } | null {
  const moves = game.moves({ square: from as CjsSquare, verbose: true }) as Move[];
  let m = moves.find((x) => x.to === to);
  if (!m) m = moves.find((x) => (x.flags.includes('k') && to[0] === 'h') || (x.flags.includes('q') && to[0] === 'a'));
  if (!m) return null;
  return { from: m.from, to: m.to, needsPromo: !!m.promotion };
}

function PromotionPicker({ color, onPick, onCancel }: { color: 'w' | 'b'; onPick: (p: string) => void; onCancel: () => void }) {
  const names: [string, string][] = [['q', 'Queen'], ['r', 'Rook'], ['b', 'Bishop'], ['n', 'Knight']];
  return (
    <div className="cc-promo" role="dialog" aria-label="Choose a piece">
      <span>Promote to:</span>
      {names.map(([p, n]) => (
        <button key={p} type="button" className="cc-btn" onClick={() => onPick(p)}>
          {n}
        </button>
      ))}
      <button type="button" className="cc-btn cc-btn-quiet" onClick={onCancel}>
        Cancel
      </button>
      <span className="cc-sr">{color === 'w' ? 'White' : 'Black'} pawn</span>
    </div>
  );
}

// ------------------------------------------------------------------ read
export function ReadView({ step, onComplete, renderPiece }: StepProps & { step: ReadStep }) {
  useEffect(() => onComplete(), []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="cc-step">
      {step.fen && (
        <div className="cc-board-wrap">
          <Board placement={parsePlacement(step.fen)} orientation={step.flip ? 'b' : 'w'} marks={step.marks} arrows={step.arrows} renderPiece={renderPiece} />
        </div>
      )}
      <p className="cc-text">{step.text}</p>
    </div>
  );
}

// --------------------------------------------------------------- collect
export function CollectView({ step, onMistake, onComplete, renderPiece }: StepProps & { step: CollectStep }) {
  const [pos, setPos] = useState(step.from);
  const [left, setLeft] = useState<string[]>(step.targets);
  const [count, setCount] = useState(0);
  const [last, setLast] = useState<[string, string] | null>(null);
  const [msg, setMsg] = useState<Msg | null>(null);
  const done = left.length === 0;

  const move = (from: string, to: string) => {
    if (done) return;
    const remaining = left.filter((t) => t !== to);
    const n = count + 1;
    setPos(to);
    setLeft(remaining);
    setCount(n);
    setLast([from, to]);
    if (remaining.length === 0) {
      if (n <= step.par) setMsg({ tone: 'good', text: `${n} moves. That is the best possible.` });
      else {
        setMsg({ tone: 'info', text: `Done in ${n} moves. It can be done in ${step.par}. Try again for a perfect score, or continue.` });
        onMistake();
      }
      onComplete();
    }
  };
  const reset = () => {
    setPos(step.from);
    setLeft(step.targets);
    setCount(0);
    setLast(null);
    setMsg(null);
  };
  const placement = { [pos]: step.piece };
  return (
    <div className="cc-step">
      <p className="cc-prompt">{step.text}</p>
      <div className="cc-board-wrap">
        <Board
          placement={placement}
          orientation="w"
          stars={left}
          lastMove={last}
          canDrag={(s) => s === pos && !done}
          targets={(f) => collectTargets(step.piece, f, new Set(left))}
          onMove={move}
          renderPiece={renderPiece}
          label="Collect the stars"
        />
      </div>
      <div className="cc-row">
        <span className="cc-counter">
          Moves: {count} (best: {step.par})
        </span>
        <button type="button" className="cc-btn cc-btn-quiet" onClick={reset}>
          Start again
        </button>
      </div>
      <Feedback msg={msg} />
    </div>
  );
}

// ------------------------------------------------------------------ move
export function MoveView({ step, onMistake, onComplete, renderPiece }: StepProps & { step: MoveStep }) {
  const lines = useMemo(() => [step.line, ...(step.altLines ?? [])], [step]);
  const game = useRef(new Chess(step.fen)).current;
  const later = useTimers();
  const pre = step.pre ?? [];
  const learner: 'w' | 'b' = pre.length % 2 === 0 ? sideToMove(step.fen) : opposite(sideToMove(step.fen));
  const [, setTick] = useState(0);
  const refresh = () => setTick((t) => t + 1);
  const [history, setHistory] = useState<string[]>([]);
  const [last, setLast] = useState<[string, string] | null>(null);
  const [phase, setPhase] = useState<'pre' | 'user' | 'busy' | 'done'>(pre.length ? 'pre' : 'user');
  const [msg, setMsg] = useState<Msg | null>(null);
  const [hint, setHint] = useState(0);
  const [misses, setMisses] = useState(0);
  const [promo, setPromo] = useState<{ from: string; to: string } | null>(null);

  useEffect(() => {
    pre.forEach((san, i) =>
      later(() => {
        const m = game.move(san);
        setLast([m.from, m.to]);
        refresh();
        if (i === pre.length - 1) setPhase('user');
      }, 700 * (i + 1)),
    );
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const ply = history.length;
  const userIndex = Math.floor(ply / 2);
  const isLast = ply === step.line.length - 1;
  const candidates = lines.filter((l) => history.every((h, i) => bare(l[i] ?? '') === bare(h)));
  const expected = candidates[0]?.[ply];
  const prompt = step.prompts?.[userIndex] ?? step.text;

  const expectedFrom = (): string | null => {
    if (!expected) return null;
    try {
      return new Chess(game.fen()).move(expected).from;
    } catch {
      return null;
    }
  };

  const finish = (text: string) => {
    setPhase('done');
    setMsg({ tone: 'good', text });
    onComplete();
  };

  const play = (from: string, to: string, promotion?: string) => {
    if (phase !== 'user') return;
    const r = resolve(game, from, to);
    if (!r) return;
    if (r.needsPromo && !promotion) {
      setPromo({ from: r.from, to: r.to });
      return;
    }
    let mv: Move;
    try {
      mv = game.move({ from: r.from, to: r.to, promotion });
    } catch {
      return;
    }
    setLast([mv.from, mv.to]);
    refresh();
    const san = mv.san;
    const inLine = candidates.some((l) => bare(l[ply] ?? '') === bare(san));
    const ok =
      inLine ||
      (isLast && (step.alts ?? []).some((a) => bare(a) === bare(san))) ||
      (isLast && step.goal === 'check' && game.inCheck()) ||
      (isLast && step.goal === 'any');
    if (game.isCheckmate()) {
      finish(inLine || step.goal === 'mate' ? step.why : 'Checkmate! Even better than the move we expected.');
      return;
    }
    if (ok) {
      const hist = [...history, san];
      setHistory(hist);
      setHint(0);
      setMisses(0);
      if (isLast) {
        finish(step.why);
        return;
      }
      setPhase('busy');
      setMsg({ tone: 'info', text: 'Good. Now watch the reply.' });
      const line = candidates.find((l) => bare(l[ply] ?? '') === bare(san)) ?? step.line;
      later(() => {
        const reply = game.move(line[ply + 1]!);
        setLast([reply.from, reply.to]);
        setHistory([...hist, reply.san]);
        setPhase('user');
        setMsg(null);
        refresh();
      }, 650);
      return;
    }
    // Wrong move: explain, then take it back.
    const key = bare(san);
    let text = step.wrong?.[key];
    if (!text && game.isStalemate()) text = 'Stalemate! Your opponent has no legal move but is not in check, so the game is a draw.';
    if (!text) text = 'Not this move. Try again.';
    setMsg({ tone: 'bad', text });
    setPhase('busy');
    setMisses((n) => n + 1);
    onMistake();
    later(() => {
      game.undo();
      setLast(null);
      setPhase('user');
      refresh();
    }, 1100);
  };

  const showMe = () => {
    if (!expected || phase !== 'user') return;
    const m = new Chess(game.fen()).move(expected);
    play(m.from, m.to, m.promotion);
  };

  const placement = parsePlacement(game.fen());
  return (
    <div className="cc-step">
      <p className="cc-prompt">{phase === 'pre' ? 'Watch the move...' : prompt}</p>
      <div className="cc-board-wrap">
        <Board
          placement={placement}
          orientation={learner}
          lastMove={last}
          check={kingInCheck(game)}
          hintSquare={hint >= 2 ? expectedFrom() : null}
          canDrag={(s) => phase === 'user' && game.get(s as CjsSquare)?.color === learner}
          targets={(f) => (phase === 'user' ? chessTargets(game, f) : [])}
          onMove={(f, t) => play(f, t)}
          renderPiece={renderPiece}
          label={(learner === 'w' ? 'White' : 'Black') + ' to move'}
        />
        {promo && (
          <PromotionPicker
            color={learner}
            onPick={(p) => {
              const pr = promo;
              setPromo(null);
              play(pr.from, pr.to, p);
            }}
            onCancel={() => setPromo(null)}
          />
        )}
      </div>
      <div className="cc-row">
        <span className="cc-counter">{learner === 'w' ? 'You play White' : 'You play Black'}</span>
        {phase !== 'done' && (
          <>
            <button type="button" className="cc-btn cc-btn-quiet" onClick={() => setHint((h) => Math.min(2, h + 1))}>
              {hint === 0 ? 'Hint' : 'Show the piece'}
            </button>
            {misses >= 2 && (
              <button type="button" className="cc-btn cc-btn-quiet" onClick={showMe}>
                Show me
              </button>
            )}
          </>
        )}
      </div>
      {hint >= 1 && phase !== 'done' && <p className="cc-hint-text">{step.hint ?? 'Look at checks first, then captures, then threats.'}</p>}
      <Feedback msg={msg} />
    </div>
  );
}

// ------------------------------------------------------------------- tap
export function TapView({ step, onMistake, onComplete, renderPiece }: StepProps & { step: TapStep }) {
  const game = useRef(new Chess(step.fen.includes('k') && step.fen.includes('K') ? step.fen : undefined)).current;
  const later = useTimers();
  const pre = step.pre ?? [];
  const [fen, setFen] = useState(step.fen);
  const [last, setLast] = useState<[string, string] | null>(null);
  const [ready, setReady] = useState(pre.length === 0);
  const [found, setFound] = useState<string[]>([]);
  const [bad, setBad] = useState<string[]>([]);
  const [msg, setMsg] = useState<Msg | null>(null);
  const [hint, setHint] = useState(false);
  const done = found.length === step.answer.length;
  const viewer: 'w' | 'b' = pre.length % 2 === 0 ? sideToMove(step.fen) : opposite(sideToMove(step.fen));

  useEffect(() => {
    pre.forEach((san, i) =>
      later(() => {
        const m = game.move(san);
        setLast([m.from, m.to]);
        setFen(game.fen());
        if (i === pre.length - 1) setReady(true);
      }, 700 * (i + 1)),
    );
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const tap = (sq: string) => {
    if (done || !ready || found.includes(sq)) return;
    if (step.answer.includes(sq)) {
      const f = [...found, sq];
      setFound(f);
      if (f.length === step.answer.length) {
        setMsg({ tone: 'good', text: step.why });
        onComplete();
      } else setMsg({ tone: 'info', text: `Yes. ${step.answer.length - f.length} more.` });
    } else {
      setBad([sq]);
      setMsg({ tone: 'bad', text: 'Not that one. Try again.' });
      onMistake();
      later(() => setBad([]), 700);
    }
  };
  return (
    <div className="cc-step">
      <p className="cc-prompt">{ready ? step.text : 'Watch the move...'}</p>
      <div className="cc-board-wrap">
        <Board
          placement={parsePlacement(fen)}
          orientation={viewer}
          lastMove={last}
          arrows={done ? step.arrows : undefined}
          good={found}
          bad={bad}
          onTap={tap}
          renderPiece={renderPiece}
          label="Tap a square"
        />
      </div>
      {!done && (
        <div className="cc-row">
          <button type="button" className="cc-btn cc-btn-quiet" onClick={() => setHint(true)}>
            Hint
          </button>
        </div>
      )}
      {hint && !done && <p className="cc-hint-text">{step.hint ?? 'Take your time and look at every square.'}</p>}
      <Feedback msg={msg} />
    </div>
  );
}

// ---------------------------------------------------------------- choice
export function ChoiceView({ step, onMistake, onComplete, renderPiece }: StepProps & { step: ChoiceStep }) {
  const [picked, setPicked] = useState<number[]>([]);
  const [msg, setMsg] = useState<Msg | null>(null);
  const done = picked.some((i) => step.options[i]!.correct);
  const pick = (i: number) => {
    if (done || picked.includes(i)) return;
    setPicked([...picked, i]);
    const o = step.options[i]!;
    if (o.correct) {
      setMsg({ tone: 'good', text: o.why });
      onComplete();
    } else {
      setMsg({ tone: 'bad', text: o.why });
      onMistake();
    }
  };
  const orientation = step.flip ? 'b' : 'w';
  return (
    <div className="cc-step">
      <p className="cc-prompt">{step.text}</p>
      {step.fen && (
        <div className="cc-board-wrap">
          <Board placement={parsePlacement(step.fen)} orientation={orientation} arrows={step.arrows} marks={step.marks} renderPiece={renderPiece} />
        </div>
      )}
      <div className="cc-options">
        {step.options.map((o, i) => {
          const state = picked.includes(i) ? (o.correct ? ' cc-opt-good' : ' cc-opt-bad') : '';
          return (
            <button key={i} type="button" className={'cc-btn cc-opt' + state} onClick={() => pick(i)} disabled={done && !picked.includes(i)}>
              {o.label}
            </button>
          );
        })}
      </div>
      <Feedback msg={msg} />
    </div>
  );
}

// ------------------------------------------------------------------ play
const VALUE: Record<string, number> = { p: 1, n: 3, b: 3, r: 5, q: 9 };

/** The lone king tries to stay in the middle and keep as many squares as it can. */
function runnerMove(game: Chess): Move | null {
  const moves = game.moves({ verbose: true }) as Move[];
  if (!moves.length) return null;
  const captures = moves.filter((m) => m.captured);
  if (captures.length) return captures.sort((a, b) => (VALUE[b.captured!] ?? 0) - (VALUE[a.captured!] ?? 0))[0] ?? null;
  let best: Move | null = null;
  let bestScore = -Infinity;
  for (const m of moves) {
    const c = new Chess(game.fen());
    c.move(m);
    const parts = c.fen().split(' ');
    parts[1] = game.turn();
    parts[3] = '-';
    let mobility = 0;
    try {
      mobility = new Chess(parts.join(' ')).moves().length;
    } catch {
      mobility = 0;
    }
    const score = mobility * 10 - centreDistance(m.to) * 4 + Math.random();
    if (score > bestScore) {
      bestScore = score;
      best = m;
    }
  }
  return best;
}

export function PlayView({ step, onMistake, onComplete, renderPiece }: StepProps & { step: PlayStep }) {
  const [game, setGame] = useState(() => new Chess(step.fen));
  const later = useTimers();
  const learner = sideToMove(step.fen);
  const [, setTick] = useState(0);
  const [last, setLast] = useState<[string, string] | null>(null);
  const [moves, setMoves] = useState(0);
  const [phase, setPhase] = useState<'user' | 'bot' | 'won' | 'lost'>('user');
  const [msg, setMsg] = useState<Msg | null>(null);
  const [hint, setHint] = useState(false);
  const [promo, setPromo] = useState<{ from: string; to: string } | null>(null);

  const lose = (text: string) => {
    setPhase('lost');
    setMsg({ tone: 'bad', text });
    onMistake();
  };
  const play = (from: string, to: string, promotion?: string) => {
    if (phase !== 'user') return;
    const r = resolve(game, from, to);
    if (!r) return;
    if (r.needsPromo && !promotion) {
      setPromo({ from: r.from, to: r.to });
      return;
    }
    const mv = game.move({ from: r.from, to: r.to, promotion });
    const n = moves + 1;
    setMoves(n);
    setLast([mv.from, mv.to]);
    setTick((t) => t + 1);
    if (game.isCheckmate()) {
      setPhase('won');
      setMsg({ tone: 'good', text: `Checkmate in ${n} moves! ${step.why}` });
      onComplete();
      return;
    }
    if (game.isStalemate()) return lose('Stalemate! The black king has no move but is not in check. That is a draw. Try again.');
    if (n >= step.maxMoves) return lose(`You used all ${step.maxMoves} moves. Try again, and make the king's box smaller each move.`);
    setPhase('bot');
    later(() => {
      const reply = runnerMove(game);
      if (!reply) return;
      game.move(reply);
      setLast([reply.from, reply.to]);
      setTick((t) => t + 1);
      if (reply.captured) return lose('The king took one of your pieces. Keep your pieces protected or far away from the king. Try again.');
      if (game.isThreefoldRepetition()) return lose('The same position came up three times. That is a draw. Try again, and keep making progress.');
      if (game.isDraw()) return lose('That is a draw. Try again.');
      setPhase('user');
    }, 450);
  };
  const retry = () => {
    setGame(new Chess(step.fen));
    setLast(null);
    setMoves(0);
    setPhase('user');
    setMsg(null);
  };
  return (
    <div className="cc-step">
      <p className="cc-prompt">{step.text}</p>
      <div className="cc-board-wrap">
        <Board
          placement={parsePlacement(game.fen())}
          orientation={learner}
          lastMove={last}
          check={kingInCheck(game)}
          canDrag={(s) => phase === 'user' && game.get(s as CjsSquare)?.color === learner}
          targets={(f) => (phase === 'user' ? chessTargets(game, f) : [])}
          onMove={(f, t) => play(f, t)}
          renderPiece={renderPiece}
          label="Checkmate the king"
        />
        {promo && (
          <PromotionPicker
            color={learner}
            onPick={(p) => {
              const pr = promo;
              setPromo(null);
              play(pr.from, pr.to, p);
            }}
            onCancel={() => setPromo(null)}
          />
        )}
      </div>
      <div className="cc-row">
        <span className="cc-counter">Moves left: {Math.max(0, step.maxMoves - moves)}</span>
        {phase === 'lost' ? (
          <button type="button" className="cc-btn" onClick={retry}>
            Try again
          </button>
        ) : (
          phase !== 'won' && (
            <>
              <button type="button" className="cc-btn cc-btn-quiet" onClick={() => setHint(true)}>
                Hint
              </button>
              <button type="button" className="cc-btn cc-btn-quiet" onClick={retry}>
                Start again
              </button>
            </>
          )
        )}
      </div>
      {hint && phase !== 'won' && step.hint && <p className="cc-hint-text">{step.hint}</p>}
      <Feedback msg={msg} />
    </div>
  );
}

// ------------------------------------------------------------------ demo
export function DemoView({ step, onComplete, renderPiece }: StepProps & { step: DemoStep }) {
  const [index, setIndex] = useState(0); // number of moves shown
  const { fen, last } = useMemo(() => {
    const g = new Chess(step.fen);
    let lm: [string, string] | null = null;
    for (let i = 0; i < index; i++) {
      const m = g.move(step.moves[i]!);
      lm = [m.from, m.to];
    }
    return { fen: g.fen(), last: lm };
  }, [index, step]);
  useEffect(() => {
    if (index === step.moves.length) onComplete();
  }, [index]); // eslint-disable-line react-hooks/exhaustive-deps
  const moveLabel = (i: number) => {
    const startNo = Number(step.fen.split(' ')[5] || 1);
    const whiteFirst = sideToMove(step.fen) === 'w';
    const plyFromWhite = i + (whiteFirst ? 0 : 1);
    const no = startNo + Math.floor(plyFromWhite / 2);
    return plyFromWhite % 2 === 0 ? `${no}. ${step.moves[i]}` : `${no}... ${step.moves[i]}`;
  };
  return (
    <div className="cc-step">
      <p className="cc-prompt">{step.text}</p>
      <div className="cc-board-wrap">
        <Board placement={parsePlacement(fen)} orientation={sideToMove(step.fen)} lastMove={last} renderPiece={renderPiece} />
      </div>
      <div className="cc-row">
        <button type="button" className="cc-btn cc-btn-quiet" onClick={() => setIndex((i) => Math.max(0, i - 1))} disabled={index === 0}>
          Back
        </button>
        <span className="cc-counter">
          {index} / {step.moves.length}
        </span>
        <button type="button" className="cc-btn" onClick={() => setIndex((i) => Math.min(step.moves.length, i + 1))} disabled={index === step.moves.length}>
          Next move
        </button>
      </div>
      <div className="cc-feedback cc-feedback-info" aria-live="polite">
        {index === 0 ? 'Press Next move to start.' : <><strong>{moveLabel(index - 1)}</strong> {step.notes[index - 1]}</>}
      </div>
    </div>
  );
}

export function StepView(props: StepProps & { step: Step }) {
  const { step } = props;
  switch (step.kind) {
    case 'read':
      return <ReadView {...props} step={step} />;
    case 'collect':
      return <CollectView {...props} step={step} />;
    case 'move':
      return <MoveView {...props} step={step} />;
    case 'tap':
      return <TapView {...props} step={step} />;
    case 'choice':
      return <ChoiceView {...props} step={step} />;
    case 'play':
      return <PlayView {...props} step={step} />;
    case 'demo':
      return <DemoView {...props} step={step} />;
  }
}
