// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
// Set up any position: choose a piece (or the eraser) and click squares, drag
// pieces to move them or off the board to remove them, or paste a FEN. The
// position is checked as it changes; practice starts only from a playable one.

import { useMemo, useState } from "react";
import { Chessboard, type PieceDropHandlerArgs, type SquareHandlerArgs, defaultPieces } from "react-chessboard";

import { STARTING_FEN } from "../board/rules";
import {
  type EditorState,
  EMPTY_STATE,
  PIECE_LETTERS,
  PIECE_NAMES,
  type Tool,
  applyTool,
  buildFen,
  movePiece,
  placement,
  possibleCastling,
  problems,
  readFen,
  stateFromFen,
} from "./editor";
import { LEVELS } from "./levels";

/** The board's own drawing of a piece, so the palette matches the board in both themes. */
function PieceImage({ letter }: { letter: string }) {
  const code = `${letter === letter.toUpperCase() ? "w" : "b"}${letter.toUpperCase()}`;
  const draw = defaultPieces[code];
  return <span className="palette__image">{draw ? draw() : letter}</span>;
}

export interface PracticeSetup {
  fen: string;
  player: "white" | "black";
  level: number;
}

interface Props {
  initialFen: string;
  initialLevel: number;
  onStart: (setup: PracticeSetup) => void;
}

export function PositionEditor({ initialFen, initialLevel, onStart }: Props) {
  const [state, setState] = useState<EditorState>(() => stateFromFen(initialFen));
  const [tool, setTool] = useState<Tool>("P");
  const [orientation, setOrientation] = useState<"white" | "black">("white");
  const [fenText, setFenText] = useState(() => buildFen(stateFromFen(initialFen)));
  const [fenError, setFenError] = useState<string | null>(null);
  const [player, setPlayer] = useState<"white" | "black">(() =>
    stateFromFen(initialFen).turn === "w" ? "white" : "black",
  );
  const [level, setLevel] = useState(initialLevel);

  const fen = buildFen(state);
  const issues = useMemo(() => problems(state), [state]);
  const allowed = possibleCastling(state.pieces);

  const update = (next: EditorState) => {
    setState(next);
    setFenText(buildFen(next));
    setFenError(null);
  };

  const onSquareClick = ({ square }: SquareHandlerArgs) =>
    update({ ...state, pieces: applyTool(state.pieces, square, tool) });
  const onPieceDrop = ({ sourceSquare, targetSquare }: PieceDropHandlerArgs): boolean => {
    update({
      ...state,
      pieces: movePiece(state.pieces, sourceSquare, targetSquare ?? null),
    });
    return true;
  };

  const applyFen = () => {
    const read = readFen(fenText);
    if (typeof read === "string") {
      setFenError(read);
      return;
    }
    setState(read);
    setFenText(buildFen(read));
    setFenError(null);
  };

  return (
    <div className="practice">
      <div className="practice__board">
        <div className="specimen">
          <Chessboard
            options={{
              id: "editor",
              position: placement(state.pieces),
              boardOrientation: orientation,
              allowDragging: true,
              allowDragOffBoard: true,
              onPieceDrop,
              onSquareClick,
              animationDurationInMs: 0,
              allowDrawingArrows: false,
              lightSquareStyle: { backgroundColor: "var(--board-light)" },
              darkSquareStyle: { backgroundColor: "var(--board-dark)" },
              lightSquareNotationStyle: {
                color: "var(--board-dark)",
                fontWeight: 600,
              },
              darkSquareNotationStyle: {
                color: "var(--board-light)",
                fontWeight: 600,
              },
              boardStyle: {
                borderRadius: "2px",
                boxShadow: "0 0 0 1px var(--graphite-600)",
              },
            }}
          />
        </div>
        <div className="palette" role="group" aria-label="Piece to place">
          {PIECE_LETTERS.map((letter) => (
            <button
              key={letter}
              type="button"
              className={`palette__piece${tool === letter ? " is-active" : ""}`}
              aria-pressed={tool === letter}
              aria-label={PIECE_NAMES[letter]}
              title={PIECE_NAMES[letter]}
              onClick={() => setTool(letter)}
            >
              <PieceImage letter={letter} />
            </button>
          ))}
          <button
            type="button"
            className={`palette__piece palette__erase${tool === "erase" ? " is-active" : ""}`}
            aria-pressed={tool === "erase"}
            onClick={() => setTool("erase")}
          >
            Eraser
          </button>
        </div>
        <p className="small muted">
          Choose a piece and click squares to place it; click a square again, or use the eraser, to clear it. Drag a
          piece to move it, or off the board to remove it.
        </p>
      </div>

      <div className="practice__panel">
        <div className="card">
          <h2 className="card__title">Position</h2>
          <div className="toolbar">
            <button type="button" className="button" onClick={() => update(stateFromFen(STARTING_FEN))}>
              Starting position
            </button>
            <button type="button" className="button" onClick={() => update(EMPTY_STATE)}>
              Clear board
            </button>
            <button
              type="button"
              className="button"
              onClick={() => setOrientation((o) => (o === "white" ? "black" : "white"))}
            >
              Flip board
            </button>
          </div>
          <fieldset className="option-set">
            <legend className="label">Side to move</legend>
            {(["w", "b"] as const).map((side) => (
              <label key={side} className="check">
                <input
                  type="radio"
                  name="editor-turn"
                  checked={state.turn === side}
                  onChange={() => update({ ...state, turn: side })}
                />
                {side === "w" ? "White" : "Black"}
              </label>
            ))}
          </fieldset>
          <fieldset className="option-set">
            <legend className="label">Castling rights</legend>
            {(
              [
                ["K", "White short"],
                ["Q", "White long"],
                ["k", "Black short"],
                ["q", "Black long"],
              ] as const
            ).map(([right, label]) => (
              <label key={right} className="check">
                <input
                  type="checkbox"
                  disabled={!allowed[right]}
                  checked={state.castling[right] && allowed[right]}
                  onChange={(e) =>
                    update({
                      ...state,
                      castling: {
                        ...state.castling,
                        [right]: e.target.checked,
                      },
                    })
                  }
                />
                {label}
              </label>
            ))}
          </fieldset>
          <label className="label" htmlFor="editor-fen">
            FEN
          </label>
          <div className="field-row import-row">
            <input
              id="editor-fen"
              className="input mono"
              value={fenText}
              spellCheck={false}
              autoComplete="off"
              onChange={(e) => setFenText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") applyFen();
              }}
            />
            <button type="button" className="button" onClick={applyFen}>
              Load FEN
            </button>
          </div>
          {fenError ? (
            <p className="error-text small" role="alert">
              {fenError}
            </p>
          ) : null}
        </div>

        <div className="card">
          <h2 className="card__title">Practice against the engine</h2>
          <fieldset className="option-set">
            <legend className="label">Play as</legend>
            {(["white", "black"] as const).map((side) => (
              <label key={side} className="check">
                <input type="radio" name="practice-side" checked={player === side} onChange={() => setPlayer(side)} />
                {side === "white" ? "White" : "Black"}
              </label>
            ))}
          </fieldset>
          <label className="label" htmlFor="practice-level">
            Engine strength
          </label>
          <select
            id="practice-level"
            className="input select"
            value={level}
            onChange={(e) => setLevel(Number(e.target.value))}
          >
            {LEVELS.map((l) => (
              <option key={l.id} value={l.id}>
                {l.label}: {l.description}
              </option>
            ))}
          </select>
          {issues.length ? (
            <ul className="small practice__issues" aria-label="Position problems">
              {issues.map((issue) => (
                <li key={issue}>{issue}</li>
              ))}
            </ul>
          ) : (
            <p className="small muted">
              The position is playable. {state.turn === "w" ? "White" : "Black"} is to move, so the first move is{" "}
              {state.turn === (player === "white" ? "w" : "b") ? "the player's" : "the engine's"}.
            </p>
          )}
          <button
            type="button"
            className="button button--primary practice__start"
            disabled={issues.length > 0}
            onClick={() => onStart({ fen, player, level })}
          >
            Start practice
          </button>
        </div>
      </div>
    </div>
  );
}
