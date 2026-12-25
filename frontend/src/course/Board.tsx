// Chess MythLab
// Copyright © 2026 Sumit Suman. All rights reserved.
import { useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode } from 'react';
import type { Arrow } from './types';
import { FILES, type Placement } from './logic';

// A self-contained SVG chessboard: click-to-move and drag-to-move, legal move
// dots, last move, arrows, marks, stars and tap feedback. Pass `renderPiece`
// to draw pieces with Chess MythLab's own piece set instead of the glyphs.

const GLYPH: Record<string, string> = { k: '\u265A', q: '\u265B', r: '\u265C', b: '\u265D', n: '\u265E', p: '\u265F' };
const NAMES: Record<string, string> = { k: 'king', q: 'queen', r: 'rook', b: 'bishop', n: 'knight', p: 'pawn' };

export function defaultPiece(piece: string): ReactNode {
  const white = piece === piece.toUpperCase();
  return (
    <text
      x={50}
      y={53}
      textAnchor="middle"
      dominantBaseline="middle"
      className={white ? 'cc-glyph cc-glyph-w' : 'cc-glyph cc-glyph-b'}
    >
      {GLYPH[piece.toLowerCase()] + '\uFE0E'}
    </text>
  );
}

export interface BoardProps {
  placement: Placement;
  orientation: 'w' | 'b';
  lastMove?: [string, string] | null;
  marks?: string[];
  arrows?: Arrow[];
  stars?: string[];
  good?: string[];
  bad?: string[];
  check?: string | null;
  hintSquare?: string | null;
  canDrag?: (square: string) => boolean;
  targets?: (from: string) => string[];
  onMove?: (from: string, to: string) => void;
  onTap?: (square: string) => void;
  renderPiece?: (piece: string) => ReactNode;
  label?: string;
}

export default function Board(props: BoardProps) {
  const { placement, orientation, lastMove, marks = [], arrows = [], stars = [], good = [], bad = [], check, hintSquare } = props;
  const svgRef = useRef<SVGSVGElement>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [drag, setDrag] = useState<{ from: string; x: number; y: number; moved: boolean } | null>(null);
  const renderPiece = props.renderPiece ?? defaultPiece;

  const xy = (square: string): [number, number] => {
    const f = FILES.indexOf(square[0]!);
    const r = Number(square[1]) - 1;
    return orientation === 'w' ? [f * 100, (7 - r) * 100] : [(7 - f) * 100, r * 100];
  };
  const toSvg = (e: ReactPointerEvent): [number, number] => {
    const svg = svgRef.current;
    if (!svg) return [0, 0];
    const pt = svg.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const m = svg.getScreenCTM();
    if (!m) return [0, 0];
    const p = pt.matrixTransform(m.inverse());
    return [p.x, p.y];
  };
  const squareAt = (x: number, y: number): string | null => {
    const c = Math.floor(x / 100);
    const r = Math.floor(y / 100);
    if (c < 0 || c > 7 || r < 0 || r > 7) return null;
    return orientation === 'w' ? FILES[c]! + (8 - r) : FILES[7 - c]! + (r + 1);
  };

  const legal = selected && props.targets ? props.targets(selected) : [];

  const onDown = (e: ReactPointerEvent<SVGSVGElement>) => {
    const [x, y] = toSvg(e);
    const sq = squareAt(x, y);
    if (!sq) return;
    if (props.onTap) {
      props.onTap(sq);
      return;
    }
    if (selected && legal.includes(sq)) {
      props.onMove?.(selected, sq);
      setSelected(null);
      return;
    }
    if (props.canDrag?.(sq)) {
      setSelected(sq);
      setDrag({ from: sq, x, y, moved: false });
      e.currentTarget.setPointerCapture?.(e.pointerId);
    } else {
      setSelected(null);
    }
  };
  const onMoveEvt = (e: ReactPointerEvent<SVGSVGElement>) => {
    if (!drag) return;
    const [x, y] = toSvg(e);
    setDrag({ ...drag, x, y, moved: drag.moved || Math.hypot(x - drag.x, y - drag.y) > 8 });
  };
  const onUp = (e: ReactPointerEvent<SVGSVGElement>) => {
    if (!drag) return;
    const [x, y] = toSvg(e);
    const sq = squareAt(x, y);
    const from = drag.from;
    setDrag(null);
    if (sq && sq !== from && props.targets?.(from).includes(sq)) {
      props.onMove?.(from, sq);
      setSelected(null);
    }
  };

  const squares = [];
  for (let r = 0; r < 8; r++) {
    for (let f = 0; f < 8; f++) {
      const name = FILES[f]! + (r + 1);
      const [x, y] = xy(name);
      const dark = (f + r) % 2 === 0;
      squares.push(<rect key={name} x={x} y={y} width={100} height={100} className={dark ? 'cc-sq-dark' : 'cc-sq-light'} />);
    }
  }
  const hl = (sqs: (string | null | undefined)[], cls: string) =>
    sqs.filter(Boolean).map((s) => {
      const [x, y] = xy(s as string);
      return <rect key={cls + s} x={x} y={y} width={100} height={100} className={cls} />;
    });

  const coords = [];
  for (let i = 0; i < 8; i++) {
    const file = orientation === 'w' ? FILES[i] : FILES[7 - i];
    const rank = orientation === 'w' ? 8 - i : i + 1;
    coords.push(
      <text key={'f' + i} x={i * 100 + 94} y={794} textAnchor="end" className={i % 2 === 1 ? 'cc-coord cc-coord-on-light' : 'cc-coord cc-coord-on-dark'}>
        {file}
      </text>,
      <text key={'r' + i} x={5} y={i * 100 + 20} className={i % 2 === 0 ? 'cc-coord cc-coord-on-light' : 'cc-coord cc-coord-on-dark'}>
        {rank}
      </text>,
    );
  }

  const describe = Object.entries(placement)
    .map(([s, p]) => `${p === p.toUpperCase() ? 'white' : 'black'} ${NAMES[p.toLowerCase()]} ${s}`)
    .join(', ');

  return (
    <svg
      ref={svgRef}
      className={'cc-board' + (props.onTap ? ' cc-board-tap' : '')}
      viewBox="0 0 800 800"
      role="img"
      aria-label={(props.label ? props.label + '. ' : '') + (describe || 'empty board')}
      onPointerDown={onDown}
      onPointerMove={onMoveEvt}
      onPointerUp={onUp}
      onPointerCancel={() => setDrag(null)}
    >
      <defs>
        <marker id="cc-arrowhead" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="3.2" markerHeight="3.2" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" className="cc-arrow-head" />
        </marker>
      </defs>
      {squares}
      {coords}
      {hl(lastMove ?? [], 'cc-last')}
      {hl(marks, 'cc-mark')}
      {hl([check], 'cc-check')}
      {hl([selected], 'cc-selected')}
      {hl([hintSquare], 'cc-hint')}
      {hl(good, 'cc-good')}
      {hl(bad, 'cc-bad')}
      {stars.map((s) => {
        const [x, y] = xy(s);
        return (
          <polygon
            key={'star' + s}
            className="cc-star"
            transform={`translate(${x} ${y})`}
            points="50,14 59,39 86,39 64,55 72,82 50,66 28,82 36,55 14,39 41,39"
          />
        );
      })}
      {Object.entries(placement).map(([s, p]) => {
        if (drag && drag.moved && drag.from === s) return null;
        const [x, y] = xy(s);
        return (
          <g key={'p' + s} transform={`translate(${x} ${y})`} className="cc-piece">
            {renderPiece(p)}
          </g>
        );
      })}
      {legal.map((s) => {
        const [x, y] = xy(s);
        return placement[s] || stars.includes(s) ? (
          <circle key={'l' + s} cx={x + 50} cy={y + 50} r={46} className="cc-legal-ring" />
        ) : (
          <circle key={'l' + s} cx={x + 50} cy={y + 50} r={15} className="cc-legal-dot" />
        );
      })}
      {arrows.map(([a, b], i) => {
        const [x1, y1] = xy(a);
        const [x2, y2] = xy(b);
        const dx = x2 - x1;
        const dy = y2 - y1;
        const len = Math.hypot(dx, dy) || 1;
        const ex = x2 + 50 - (dx / len) * 22;
        const ey = y2 + 50 - (dy / len) * 22;
        return <line key={'a' + i} x1={x1 + 50} y1={y1 + 50} x2={ex} y2={ey} className="cc-arrow" markerEnd="url(#cc-arrowhead)" />;
      })}
      {drag && drag.moved && placement[drag.from] && (
        <g transform={`translate(${drag.x - 50} ${drag.y - 50})`} className="cc-piece cc-dragging">
          {renderPiece(placement[drag.from]!)}
        </g>
      )}
    </svg>
  );
}
