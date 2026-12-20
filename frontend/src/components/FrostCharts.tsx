import { useState } from 'react';
import type { HourlyPoint } from '../types';

interface FrostChartsProps {
  timeline: HourlyPoint[];
  peak: HourlyPoint;
}

const SEV_COLOR: Record<string, string> = {
  CRITICAL: '#dc2626',
  MODERATE: '#d97706',
  LOW: '#16a34a',
};

export function FrostCharts({ timeline, peak }: FrostChartsProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (!timeline.length) return null;

  // 1. Dual-line SVG chart geometry (Temperature & Dew Point)
  const w = 560;
  const h = 190;
  const padL = 38;
  const padR = 16;
  const padT = 18;
  const padB = 28;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const allTemps = timeline.flatMap((p) => [p.tempC, p.dewPointC]);
  const minVal = Math.floor(Math.min(-2, ...allTemps) - 1);
  const maxVal = Math.ceil(Math.max(6, ...allTemps) + 1);
  const span = Math.max(1, maxVal - minVal);

  const xAt = (i: number) =>
    timeline.length === 1 ? padL + plotW / 2 : padL + (i / (timeline.length - 1)) * plotW;
  const yAt = (val: number) => padT + ((maxVal - val) / span) * plotH;

  const tempPoints = timeline.map((p, i) => `${xAt(i).toFixed(1)},${yAt(p.tempC).toFixed(1)}`).join(' ');
  const dewPoints = timeline.map((p, i) => `${xAt(i).toFixed(1)},${yAt(p.dewPointC).toFixed(1)}`).join(' ');
  const tempArea = `${padL},${padT + plotH} ${tempPoints} ${xAt(timeline.length - 1).toFixed(1)},${padT + plotH}`;

  const freezeY = Math.min(padT + plotH, Math.max(padT, yAt(2.0)));

  // 2. Severity Donut Chart counts
  const counts = timeline.reduce(
    (acc, pt) => {
      acc[pt.severity] = (acc[pt.severity] || 0) + 1;
      return acc;
    },
    { CRITICAL: 0, MODERATE: 0, LOW: 0 } as Record<string, number>
  );

  const total = timeline.length;
  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  const segments = (['CRITICAL', 'MODERATE', 'LOW'] as const).map((sev) => ({
    sev,
    count: counts[sev],
    pct: Math.round((counts[sev] / total) * 100),
    len: (counts[sev] / total) * circumference,
  }));

  let offset = 0;
  const activePt = hoverIdx !== null ? timeline[hoverIdx] : peak;

  return (
    <div className="charts-wrapper">
      <div className="charts-top-grid">
        {/* Temperature & Dew Point Line Chart */}
        <div className="chart-panel">
          <div className="chart-header">
            <strong>Overnight Temperature &amp; Dew Point (&deg;C)</strong>
            <span className="muted">
              {activePt.time.slice(11, 16)}: {activePt.tempC.toFixed(1)}&deg;C | Dew {activePt.dewPointC.toFixed(1)}&deg;C
            </span>
          </div>
          <svg
            viewBox={`0 0 ${w} ${h}`}
            className="svg-chart"
            role="img"
            aria-label="Overnight temperature and dew point line chart"
          >
            {/* Danger frost zone <= 2C */}
            <rect
              x={padL}
              y={freezeY}
              width={plotW}
              height={Math.max(0, padT + plotH - freezeY)}
              fill="rgba(220, 38, 38, 0.10)"
            />
            <line
              x1={padL}
              y1={freezeY}
              x2={padL + plotW}
              y2={freezeY}
              stroke="#dc2626"
              strokeDasharray="4 4"
              strokeWidth="1"
            />
            <text x={padL + 4} y={Math.max(padT + 10, freezeY - 4)} fontSize="9" fill="#dc2626">
              Frost Danger (&le;2&deg;C)
            </text>

            {/* Y-axis min/max labels */}
            <text x={4} y={padT + 8} fontSize="10" fill="currentColor" opacity="0.65">
              {maxVal}&deg;
            </text>
            <text x={4} y={padT + plotH} fontSize="10" fill="currentColor" opacity="0.65">
              {minVal}&deg;
            </text>

            {/* Temp Area + Line */}
            <polygon points={tempArea} fill="rgba(15, 98, 254, 0.12)" />
            <polyline fill="none" stroke="#0f62fe" strokeWidth="2.5" points={tempPoints} />

            {/* Dew Point Line */}
            <polyline
              fill="none"
              stroke="#0ea5e9"
              strokeWidth="2"
              strokeDasharray="5 4"
              points={dewPoints}
            />

            {/* Interactive Points + X Labels */}
            {timeline.map((pt, i) => {
              const cx = xAt(i);
              const cy = yAt(pt.tempC);
              const isSelected = pt.time === activePt.time;
              return (
                <g key={pt.time} onMouseEnter={() => setHoverIdx(i)} onMouseLeave={() => setHoverIdx(null)}>
                  <circle
                    cx={cx}
                    cy={cy}
                    r={isSelected ? 5.5 : 3.5}
                    fill={SEV_COLOR[pt.severity]}
                    stroke="#ffffff"
                    strokeWidth="1.5"
                    style={{ cursor: 'pointer' }}
                  />
                  {i % 2 === 0 && (
                    <text
                      x={cx}
                      y={h - 8}
                      textAnchor="middle"
                      fontSize="9.5"
                      fill="currentColor"
                      opacity="0.7"
                    >
                      {pt.time.slice(11, 16)}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
          <div className="chart-legend">
            <span><i className="dot" style={{ background: '#0f62fe' }} /> Air Temp</span>
            <span><i className="dot" style={{ background: '#0ea5e9' }} /> Dew Point</span>
            <span><i className="dot" style={{ background: '#dc2626' }} /> Critical Frost</span>
          </div>
        </div>

        {/* Severity Breakdown Donut Chart */}
        <div className="chart-panel donut-panel">
          <div className="chart-header">
            <strong>12h Risk Distribution</strong>
          </div>
          <div className="donut-body">
            <svg viewBox="0 0 120 120" className="donut-svg" role="img" aria-label="12 hour frost severity distribution pie chart">
              <circle cx="60" cy="60" r={radius} fill="none" stroke="var(--border)" strokeWidth="14" />
              {segments.map((seg) => {
                if (seg.len <= 0) return null;
                const el = (
                  <circle
                    key={seg.sev}
                    cx="60"
                    cy="60"
                    r={radius}
                    fill="none"
                    stroke={SEV_COLOR[seg.sev]}
                    strokeWidth="14"
                    strokeDasharray={`${seg.len} ${circumference - seg.len}`}
                    strokeDashoffset={-offset}
                    transform="rotate(-90 60 60)"
                  />
                );
                offset += seg.len;
                return el;
              })}
              <text x="60" y="57" textAnchor="middle" fontSize="16" fontWeight="700" fill="currentColor">
                {peak.riskScore}
              </text>
              <text x="60" y="72" textAnchor="middle" fontSize="9" fill="currentColor" opacity="0.7">
                PEAK RISK
              </text>
            </svg>
            <div className="donut-legend">
              {segments.map((seg) => (
                <div key={seg.sev} className="donut-row">
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}>
                    <i className="dot" style={{ background: SEV_COLOR[seg.sev] }} />
                    {seg.sev}
                  </span>
                  <strong>{seg.count}h ({seg.pct}%)</strong>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Hourly Risk Score Bar Chart */}
      <div className="chart-panel" style={{ marginTop: '0.85rem' }}>
        <div className="chart-header">
          <strong>Hourly Frost Risk Score (0–100)</strong>
          <span className="muted">Hover a bar or point to inspect</span>
        </div>
        <div className="bar-chart" role="img" aria-label="Hourly frost risk score bar chart">
          {timeline.map((pt, i) => (
            <div
              key={pt.time}
              className="bar-col"
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
              title={`${pt.time.slice(11, 16)} — Risk ${pt.riskScore}/100 (${pt.severity}), ${pt.tempC.toFixed(1)}°C`}
            >
              <span className="bar-val">{pt.riskScore}</span>
              <div className="bar-track">
                <div
                  className="bar-fill"
                  style={{
                    height: `${Math.max(6, pt.riskScore)}%`,
                    background: SEV_COLOR[pt.severity],
                  }}
                />
              </div>
              <span className="bar-lbl">{pt.time.slice(11, 13)}h</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
