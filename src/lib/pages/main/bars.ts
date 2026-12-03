// Geometry of the leaderboard column chart (MAIN-BARS-01..05). Pure: the component draws what this returns.
// The value sits above each column, with the name angled beneath it.

import type { Row } from '$lib/core/scoring';

/** Rows with an overall score, highest score first. Exact ties keep their input order. */
export function barRows(rows: readonly Row[]): Row[] {
  return rows.filter((r) => r.overall.score !== null).sort((a, b) => b.overall.score! - a.overall.score!);
}

/** "qwen3.6-35b-a3b · on": the reasoning level is what tells two rows of a model apart (B-15). */
export function barName(r: Pick<Row, 'label' | 'inProgress'>): string {
  return r.label.replace(/ \(reasoning ([^)]+)\)$/, ' · $1') + (r.inProgress ? ' *' : '');
}

/** At most 29 characters and an ellipsis past 30 (B-15). */
export function shortName(name: string): string {
  return name.length > 30 ? name.slice(0, 29) + '…' : name;
}

export interface Bar {
  row: Row;
  kind: 'local' | 'cloud';
  /** Name as drawn (shortened when needed). */
  shown: string;
  score: number;
  /** The bar rectangle. */
  x: number;
  y: number;
  w: number;
  h: number;
  /** The focusable hit area. */
  hx: number;
  hy: number;
  hw: number;
  hh: number;
  /** Where the value text sits, and the name text. */
  vx: number;
  vy: number;
  nx: number;
  ny: number;
  path: string;
}

export interface BarLayout {
  width: number;
  height: number;
  /** y axis lines. */
  ticks: { v: number; y: number }[];
  left: number;
  right: number;
  bars: Bar[];
}

/** A column is square at the baseline and rounded (4 px) at its data end. */
export function barPath(p: { x: number; y: number; w: number; h: number }): string {
  const r = Math.min(4, p.w / 2, p.h / 2);
  const { x, y, w, h } = p;
  return `M${x} ${y + h}V${y + r}Q${x} ${y} ${x + r} ${y}H${x + w - r}Q${x + w} ${y} ${x + w} ${y + r}V${y + h}Z`;
}

export function layoutBars(rows: readonly Row[], yMax: number, width: number): BarLayout {
  const bars: Bar[] = [];
  const base = {
    x: 0,
    y: 0,
    w: 0,
    h: 0,
    hx: 0,
    hy: 0,
    hw: 0,
    hh: 0,
    vx: 0,
    vy: 0,
    nx: 0,
    ny: 0,
    path: '',
  };
  const mk = (row: Row, shown: string): Bar => ({
    ...base,
    row,
    kind: row.local ? 'local' : 'cloud',
    shown,
    score: row.overall.score!,
  });
  const first = rows[0] ? barName(rows[0]) : '';
  const m = { top: 22, right: 8, bottom: 136, left: 36 };
  const plotH = 300 - m.top - m.bottom + 100;
  const height = m.top + plotH + m.bottom;
  const n = Math.max(1, rows.length);
  const pad = Math.max(60, Math.min(124, first.length * 5.2 + 4)); // room for the first angled name
  const narrow = width < 640;
  const minSlot = narrow ? 64 : 56;
  const total = Math.max(width, m.left + pad + n * minSlot + m.right);
  const slot = (total - m.left - pad - m.right) / n;
  const bwid = narrow ? 40 : 24;
  const yv = (v: number) => m.top + (1 - v / yMax) * plotH;
  rows.forEach((row, i) => {
    const cx = m.left + pad + slot * (i + 0.5);
    const name = barName(row);
    const b = mk(row, shortName(name));
    const top = yv(b.score);
    Object.assign(b, {
      x: cx - bwid / 2,
      y: top,
      w: bwid,
      h: Math.max(2, yv(0) - top),
      hx: cx - slot / 2,
      hy: m.top,
      hw: slot,
      hh: plotH + m.bottom,
      vx: cx,
      vy: top - 6,
      nx: cx + 4,
      ny: yv(0) + 12,
    });
    b.path = barPath(b);
    bars.push(b);
  });
  return {
    width: total,
    height,
    ticks: [0, yMax / 2, yMax].map((v) => ({ v, y: yv(v) })),
    left: m.left,
    right: m.right,
    bars,
  };
}
