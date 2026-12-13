/* Shared chart pieces: thin marks, recessive grid, hover tooltips, legends with text labels. */
import type { ReactNode } from "react";
import type { RiskBand } from "../api/types";
import { BAND_COLOR, BANDS, int } from "../format";

export const axisProps = {
  tick: { fill: "#8a93a3", fontSize: 11 },
  axisLine: { stroke: "#d5d9e0" },
  tickLine: false,
} as const;

export function BandLegend({ bands = BANDS }: { bands?: RiskBand[] }) {
  return (
    <div className="legend" aria-label="Legend">
      {bands.map((b) => <span key={b}><i style={{ background: BAND_COLOR[b] }} />{b} risk</span>)}
    </div>
  );
}

interface TTPayload { name?: string | number; value?: number | string; color?: string; dataKey?: string | number; payload?: Record<string, unknown> }

export function Tooltip({ active, payload, label, format = (v) => int(Number(v)), title }: {
  active?: boolean; payload?: TTPayload[]; label?: ReactNode; format?: (v: unknown, key?: string) => ReactNode; title?: (label: ReactNode, p?: Record<string, unknown>) => ReactNode;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="tt">
      <div className="tt-title">{title ? title(label, payload[0].payload) : label}</div>
      {payload.map((p, i) => (
        <div className="tt-row" key={i}>
          <span><i style={{ background: p.color }} />{p.name}</span>
          <strong className="num">{format(p.value, String(p.dataKey))}</strong>
        </div>
      ))}
    </div>
  );
}

/** Proportional split of one whole (no baseline), with a legend carrying the numbers. */
export function SegmentBar({ counts, total }: { counts: Record<RiskBand, number>; total: number }) {
  if (!total) return null;
  return (
    <div className="stack">
      <div className="segbar" role="img" aria-label={BANDS.map((b) => `${b}: ${counts[b]}`).join(", ")}>
        {BANDS.filter((b) => counts[b] > 0).map((b) => (
          <span key={b} style={{ width: `${(counts[b] / total) * 100}%`, background: BAND_COLOR[b] }} title={`${b}: ${counts[b]}`} />
        ))}
      </div>
      <div className="legend">
        {BANDS.map((b) => (
          <span key={b}><i style={{ background: BAND_COLOR[b] }} />{b} <strong className="num" style={{ color: "var(--text)" }}>{int(counts[b])}</strong> ({Math.round((counts[b] / total) * 100)}%)</span>
        ))}
      </div>
    </div>
  );
}
