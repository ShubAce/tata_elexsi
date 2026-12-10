/** Chart tokens for Recharts / SVG. Every value is a CSS variable, so charts follow the dark / light theme with no
 *  code changes (CSS variables resolve in SVG presentation attributes and inline styles).
 *
 *  SERIES: categorical, fixed order cyan, pink, lime, violet. Validated with the dataviz validator, all pairs:
 *  dark  #2ea4dc #dd63a7 #83af3e #9172fe on #050a14 / #08111f / #0c172a (CVD ΔE >= 9.0, normal >= 16.8);
 *  light #0a74b5 #c23f86 #5c9420 #8f73f5 on #ffffff / #f7f9fc / #eef1f6 (CVD ΔE >= 8.4, normal >= 16.9).
 *  Never use series colours and status colours in one chart; gold only on the go-live gate line.
 *  Need transparency? Use color-mix(in srgb, <token> 60%, transparent) - never append hex alpha to a token. */
export const SERIES = [
  "var(--color-series-1)",
  "var(--color-series-2)",
  "var(--color-series-3)",
  "var(--color-series-4)",
] as const;

export const CHART = {
  grid: "var(--color-chart-grid)",
  axis: "var(--color-chart-axis)",
  tick: "var(--color-fg-3)",
  ink: "var(--color-fg)",
  ink2: "var(--color-fg-2)",
  font: "var(--font-inter), Segoe UI, sans-serif",
  accent: "var(--color-accent)",
  gold: "var(--color-gold)",
  pass: "var(--color-pass)",
  warn: "var(--color-warn)",
  fail: "var(--color-fail)",
  /** the card colour, for 2px rings around overlapping marks */
  surface: "var(--color-card)",
} as const;

export const axisProps = {
  stroke: CHART.axis,
  tick: { fill: CHART.tick, fontSize: 12 },
  tickLine: false,
  axisLine: { stroke: CHART.axis },
} as const;

/** Recharts <Tooltip> styling on the overlay surface (both themes). */
export const tooltipProps = {
  cursor: { fill: "color-mix(in srgb, var(--color-tint) 6%, transparent)", stroke: "var(--color-line-3)" },
  contentStyle: {
    background: "var(--color-overlay)",
    border: "1px solid var(--color-line-2)",
    borderRadius: 10,
    boxShadow: "var(--sh-overlay)",
    padding: "8px 12px",
    fontSize: 12.5,
    color: "var(--color-fg)",
  },
  labelStyle: { color: "var(--color-fg)", fontWeight: 600, marginBottom: 4 },
  itemStyle: { color: "var(--color-fg-2)", padding: 0 },
} as const;
