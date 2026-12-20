import { useId, useState } from 'react';
import { Activity, BarChart3, Droplets, Wind } from 'lucide-react';

function getScoreTone(hour) {
  if (hour.status === 'missing') return 'missing';
  if (hour.score >= 80) return 'good';
  if (hour.score >= 60) return 'cautious';
  return 'bad';
}

function formatWindow(label) {
  return (label || '—').replace(/\s+-\s+/g, ' – ');
}

function buildSmoothPath(points) {
  if (points.length === 0) return '';
  if (points.length === 1) return `M ${points[0].x.toFixed(1)} ${points[0].y.toFixed(1)}`;
  let d = `M ${points[0].x.toFixed(1)} ${points[0].y.toFixed(1)}`;
  for (let i = 0; i < points.length - 1; i += 1) {
    const p0 = points[i];
    const p1 = points[i + 1];
    const cx = (p0.x + p1.x) / 2;
    d += ` C ${cx.toFixed(1)} ${p0.y.toFixed(1)}, ${cx.toFixed(1)} ${p1.y.toFixed(1)}, ${p1.x.toFixed(1)} ${p1.y.toFixed(1)}`;
  }
  return d;
}

function buildAreaPath(points, baselineY) {
  if (points.length < 2) return '';
  const line = buildSmoothPath(points);
  const last = points[points.length - 1];
  const first = points[0];
  return `${line} L ${last.x.toFixed(1)} ${baselineY.toFixed(1)} L ${first.x.toFixed(1)} ${baselineY.toFixed(1)} Z`;
}

function splitSegments(points) {
  const segments = [];
  let current = [];
  points.forEach((point, idx) => {
    if (idx > 0 && point.idx !== points[idx - 1].idx + 1) {
      if (current.length) segments.push(current);
      current = [];
    }
    current.push(point);
  });
  if (current.length) segments.push(current);
  return segments;
}

export default function TelemetryChart({
  hours,
  bestWindow,
  summary,
  calibration,
  mode,
  routeInfo,
  demoMissing,
  demoDivergence,
  onToggleDemoMissing,
  onToggleDemoDivergence,
}) {
  const gradId = useId().replace(/:/g, '');
  const initialIndex = bestWindow?.startIndex ?? hours.findIndex((h) => h.status === 'ok');
  const [selectedIndex, setSelectedIndex] = useState(initialIndex >= 0 ? initialIndex : 0);
  const [hovered, setHovered] = useState(false);
  const [viewType, setViewType] = useState('chart');

  const selectedHour = hours[selectedIndex] || hours[0];

  const W = 760;
  const H = 310;
  const PAD = { top: 42, right: 58, bottom: 42, left: 58 };
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const baselineY = PAD.top + plotH;

  const xAt = (idx) =>
    hours.length <= 1 ? PAD.left : PAD.left + (idx / (hours.length - 1)) * plotW;

  const maxPm = Math.max(
    160,
    Math.ceil(Math.max(...hours.map((h) => Math.max(h.pm25 || 0, h.modelPm25 || 0))) / 40) * 40
  );
  const maxVis = Math.max(
    10,
    Math.ceil(Math.max(...hours.map((h) => h.visibilityKm || 0)) / 2) * 2
  );

  const yPm = (val) => PAD.top + plotH - (Math.min(maxPm, val) / maxPm) * plotH;
  const yVis = (val) => PAD.top + plotH - (Math.min(maxVis, val) / maxVis) * plotH;

  const validPmPoints = [];
  const validModelPmPoints = [];
  const validVisPoints = [];

  hours.forEach((h, idx) => {
    const x = xAt(idx);
    if (h.pm25 !== null && h.pm25 !== undefined) {
      validPmPoints.push({ idx, x, y: yPm(h.pm25), val: h.pm25 });
    }
    if (h.modelPm25 !== null && h.modelPm25 !== undefined) {
      validModelPmPoints.push({ idx, x, y: yPm(h.modelPm25), val: h.modelPm25 });
    }
    if (h.visibilityKm !== null && h.visibilityKm !== undefined) {
      validVisPoints.push({ idx, x, y: yVis(h.visibilityKm), val: h.visibilityKm });
    }
  });

  const visSegments = splitSegments(validVisPoints);
  const pmSegments = splitSegments(validPmPoints);
  const showModelOverlay = calibration?.applied && validModelPmPoints.length >= 2;
  const visTicks = [0, Math.round(maxVis / 2), maxVis];
  const pmTicks = [0, Math.round(maxPm / 2), maxPm];

  function handleStepKey(e, idx) {
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      setSelectedIndex(Math.min(hours.length - 1, idx + 1));
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      setSelectedIndex(Math.max(0, idx - 1));
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      setSelectedIndex(idx);
    }
  }

  // Tooltip geometry clamped cleanly inside SVG bounds
  const tooltipW = 174;
  const tooltipH = 62;
  const selectedX = selectedHour ? xAt(selectedHour.index) : PAD.left;
  const tooltipX = Math.min(
    W - PAD.right - tooltipW,
    Math.max(PAD.left + 4, selectedX - tooltipW / 2)
  );

  return (
    <section className="surface-card chart-section" aria-labelledby="telemetry-heading">
      <div className="section-head">
        <div>
          <h2 id="telemetry-heading" className="section-title display-title">
            The next 12 hours
          </h2>
          <p className="section-sub">
            Visibility and PM2.5, hour by hour · {summary.validHours} of {summary.totalHours} hours scored
            {summary.excludedHours > 0 ? ` · ${summary.excludedHours} excluded` : ''}
            {mode === 'corridor' && routeInfo ? ` · +${routeInfo.travelHours}h arrival offset` : ''}
          </p>
        </div>

        <div className="chart-controls">
          <div className="lab-controls" role="group" aria-label="Scenario simulations">
            <button
              type="button"
              className={`toggle-btn ${demoMissing ? 'is-active' : ''}`}
              onClick={onToggleDemoMissing}
              aria-pressed={demoMissing}
            >
              Simulate missing hour
            </button>
            <button
              type="button"
              className={`toggle-btn ${demoDivergence ? 'is-active' : ''}`}
              onClick={onToggleDemoDivergence}
              aria-pressed={demoDivergence}
            >
              Simulate ground spike
            </button>
          </div>

          <div className="segmented-control" role="group" aria-label="View format">
            <button
              type="button"
              className={viewType === 'chart' ? 'is-active' : ''}
              onClick={() => setViewType('chart')}
              aria-pressed={viewType === 'chart'}
            >
              <Activity size={15} strokeWidth={1.9} aria-hidden="true" />
              <span>Chart</span>
            </button>
            <button
              type="button"
              className={viewType === 'bars' ? 'is-active' : ''}
              onClick={() => setViewType('bars')}
              aria-pressed={viewType === 'bars'}
            >
              <BarChart3 size={15} strokeWidth={1.9} aria-hidden="true" />
              <span>Hourly bars</span>
            </button>
          </div>
        </div>
      </div>

      {viewType === 'chart' ? (
        <div className="chart-frame">
          <div className="chart-legend">
            <span><i className="swatch swatch-vis" aria-hidden="true" /> Visibility (km)</span>
            <span>
              <i className="swatch swatch-pm" aria-hidden="true" />
              {calibration?.applied ? 'Calibrated PM2.5 (µg/m³)' : 'PM2.5 (µg/m³)'}
            </span>
            {showModelOverlay && (
              <span><i className="swatch swatch-model" aria-hidden="true" /> Uncalibrated CAMS model</span>
            )}
            <span><i className="swatch swatch-band" aria-hidden="true" /> Best 2-hour window</span>
          </div>

          <p className="chart-mobile-hint">Swipe sideways to see all 12 hours.</p>

          <div className="chart-scroll">
          <svg
            viewBox={`0 0 ${W} ${H}`}
            className="instrument-svg"
            role="img"
            aria-label="12 hour visibility and PM2.5 interactive forecast chart"
          >
            <defs>
              <linearGradient id={`visFill-${gradId}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#0b8f99" stopOpacity="0.22" />
                <stop offset="100%" stopColor="#0b8f99" stopOpacity="0" />
              </linearGradient>
              <linearGradient id={`bandFill-${gradId}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#12a37c" stopOpacity="0.18" />
                <stop offset="100%" stopColor="#12a37c" stopOpacity="0.03" />
              </linearGradient>
            </defs>

            {[0, 0.5, 1].map((frac, i) => {
              const y = PAD.top + plotH * (1 - frac);
              return (
                <g key={frac}>
                  <line x1={PAD.left} y1={y} x2={W - PAD.right} y2={y} className="grid-rule" />
                  <text x={PAD.left - 10} y={y + 4} textAnchor="end" className="axis-label axis-vis">
                    {visTicks[i]} km
                  </text>
                  <text x={W - PAD.right + 10} y={y + 4} textAnchor="start" className="axis-label axis-pm">
                    {pmTicks[i]}
                  </text>
                </g>
              );
            })}

            <text x={W - 6} y={20} textAnchor="end" className="axis-unit">
              PM2.5 µg/m³
            </text>

            {maxVis >= 2 && (
              <g>
                <line
                  x1={PAD.left}
                  y1={yVis(1.0)}
                  x2={W - PAD.right}
                  y2={yVis(1.0)}
                  className="fog-threshold-line"
                />
                <text x={W - PAD.right - 6} y={yVis(1.0) - 6} textAnchor="end" className="threshold-label">
                  1 km fog line
                </text>
              </g>
            )}

            {bestWindow && (() => {
              const bandStart = Math.max(PAD.left, xAt(bestWindow.startIndex) - 14);
              const bandEnd = Math.min(W - PAD.right, xAt(bestWindow.endIndex) + 14);
              return (
                <g>
                  <rect
                    x={bandStart}
                    y={PAD.top}
                    width={Math.max(24, bandEnd - bandStart)}
                    height={plotH}
                    rx="8"
                    fill={`url(#bandFill-${gradId})`}
                    className="best-band-rect"
                  />
                  <text
                    x={(bandStart + bandEnd) / 2}
                    y={30}
                    textAnchor="middle"
                    className="best-band-label"
                  >
                    {formatWindow(bestWindow.label)}
                  </text>
                </g>
              );
            })()}

            {visSegments.map((segment, idx) =>
              segment.length >= 2 ? (
                <path
                  key={`vis-area-${idx}`}
                  d={buildAreaPath(segment, baselineY)}
                  fill={`url(#visFill-${gradId})`}
                />
              ) : null
            )}

            {selectedHour && (
              <line
                x1={selectedX}
                y1={PAD.top}
                x2={selectedX}
                y2={baselineY}
                className="crosshair-line"
              />
            )}

            {showModelOverlay && (
              <path fill="none" d={buildSmoothPath(validModelPmPoints)} className="series-model" />
            )}
            {pmSegments.map((segment, idx) =>
              segment.length >= 2 ? (
                <path
                  key={`pm-line-${idx}`}
                  fill="none"
                  d={buildSmoothPath(segment)}
                  className="series-pm"
                />
              ) : null
            )}
            {visSegments.map((segment, idx) =>
              segment.length >= 2 ? (
                <path
                  key={`vis-line-${idx}`}
                  fill="none"
                  d={buildSmoothPath(segment)}
                  className="series-vis"
                />
              ) : null
            )}

            {hours.map((h, idx) => {
              const x = xAt(idx);
              const isSelected = selectedHour?.index === idx;
              const colW = hours.length > 1 ? plotW / (hours.length - 1) : plotW;

              return (
                <g key={h.time}>
                  {h.status === 'missing' && (
                    <text x={x} y={baselineY - 12} textAnchor="middle" className="missing-marker">
                      Missing
                    </text>
                  )}
                  {h.pm25 !== null && h.pm25 !== undefined && (
                    <circle cx={x} cy={yPm(h.pm25)} r={isSelected ? 5.5 : 3.2} className="point-pm" />
                  )}
                  {h.visibilityKm !== null && h.visibilityKm !== undefined && (
                    <circle cx={x} cy={yVis(h.visibilityKm)} r={isSelected ? 5.5 : 3.2} className="point-vis" />
                  )}
                  <text
                    x={x}
                    y={H - 12}
                    textAnchor="middle"
                    className={`x-axis-label ${isSelected ? 'is-selected' : ''}`}
                  >
                    {h.hourLabel}
                  </text>
                  <rect
                    x={Math.max(PAD.left, x - colW / 2)}
                    y={PAD.top}
                    width={colW}
                    height={plotH + 28}
                    fill="transparent"
                    className="hit-col"
                    tabIndex={0}
                    role="button"
                    aria-label={`Inspect ${h.hourLabel} IST`}
                    onMouseEnter={() => {
                      setSelectedIndex(idx);
                      setHovered(true);
                    }}
                    onMouseLeave={() => setHovered(false)}
                    onFocus={() => {
                      setSelectedIndex(idx);
                      setHovered(true);
                    }}
                    onBlur={() => setHovered(false)}
                    onClick={() => {
                      setSelectedIndex(idx);
                      setHovered(true);
                    }}
                    onKeyDown={(e) => handleStepKey(e, idx)}
                  />
                </g>
              );
            })}

            {/* Floating interactive tooltip */}
            {selectedHour && hovered && (
              <g transform={`translate(${tooltipX}, ${PAD.top + 6})`} className="chart-tooltip" pointerEvents="none">
                <rect width={tooltipW} height={tooltipH} rx="12" className="tooltip-bg" />
                <text x="12" y="19" className="tooltip-head">
                  {selectedHour.hourLabel} IST · {selectedHour.status === 'missing' ? 'Excluded' : `${selectedHour.score}/100`}
                </text>
                <text x="12" y="37" className="tooltip-row vis">
                  Vis {selectedHour.visibilityKm !== null ? `${selectedHour.visibilityKm.toFixed(1)} km` : '—'}
                </text>
                <text x="94" y="37" className="tooltip-row pm">
                  PM {selectedHour.pm25 !== null ? `${Math.round(selectedHour.pm25)}` : '—'}
                </text>
                <text x="12" y="52" className="tooltip-sub">
                  {selectedHour.windSpeedKmh !== null ? `Wind ${selectedHour.windSpeedKmh} km/h` : 'Missing reading'}
                </text>
              </g>
            )}
          </svg>
          </div>
        </div>
      ) : (
        <div className="ribbon-container">
          <div className="ribbon-12" role="list" aria-label="12-hour score breakdown">
            {hours.map((hour) => {
              const tone = getScoreTone(hour);
              const isSelected = selectedHour && selectedHour.index === hour.index;
              const barHeight = hour.status === 'missing' ? 16 : Math.max(16, hour.score);
              return (
                <button
                  key={hour.time}
                  type="button"
                  role="listitem"
                  onClick={() => setSelectedIndex(hour.index)}
                  className={[
                    'slot-cell',
                    `tone-${tone}`,
                    hour.isBestWindow ? 'is-best' : '',
                    isSelected ? 'is-selected' : '',
                  ]
                    .filter(Boolean)
                    .join(' ')}
                  aria-pressed={isSelected}
                  aria-label={`${hour.hourLabel} IST, ${hour.status === 'missing' ? 'excluded' : `score ${hour.score} out of 100`}`}
                >
                  <span className="slot-time mono">{hour.hourLabel}</span>
                  <span className="slot-bar-track" aria-hidden="true">
                    <span className={`slot-bar tone-${tone}`} style={{ height: `${barHeight}%` }} />
                  </span>
                  <span className="slot-score mono">
                    {hour.status === 'missing' ? '—' : hour.score}
                  </span>
                  <span className="slot-meta mono">
                    {hour.visibilityKm !== null ? `${hour.visibilityKm.toFixed(1)} km` : '—'}
                  </span>
                  <span className="slot-meta mono">
                    {hour.pm25 !== null ? `${Math.round(hour.pm25)} PM` : '—'}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {selectedHour && (
        <div className="inspector-bar" aria-live="polite">
          <div className="inspector-primary">
            <span className="inspector-hour mono">
              {selectedHour.hourLabel} IST
              {mode === 'corridor' && selectedHour.arrivalHourLabel
                ? ` → Arrive ${selectedHour.arrivalHourLabel}`
                : ''}
            </span>
            <span className={`inspector-status tone-${getScoreTone(selectedHour)}`}>
              {selectedHour.status === 'missing' ? 'Excluded · missing data' : `Score ${selectedHour.score}/100`}
            </span>
            {selectedHour.isBestWindow && <span className="inspector-best">Inside best 2h window</span>}
          </div>

          <div className="inspector-figures">
            <span>
              Visibility{' '}
              <strong className="mono">
                {selectedHour.visibilityKm !== null ? `${selectedHour.visibilityKm.toFixed(2)} km` : 'Missing'}
              </strong>
            </span>
            <span>
              {calibration?.applied ? 'Calibrated PM2.5' : 'PM2.5'}{' '}
              <strong className="mono">
                {selectedHour.pm25 !== null ? `${selectedHour.pm25.toFixed(1)} µg/m³` : 'Missing'}
              </strong>
              {calibration?.applied && selectedHour.modelPm25 !== null && (
                <span className="muted-mono mono"> (CAMS {selectedHour.modelPm25.toFixed(0)})</span>
              )}
            </span>
            {selectedHour.windSpeedKmh !== null && (
              <span className="figure-with-icon">
                <Wind size={15} strokeWidth={1.8} aria-hidden="true" />
                <span className="mono nowrap">{selectedHour.windSpeedKmh} km/h</span>
              </span>
            )}
            {selectedHour.humidityPct !== null && (
              <span className="figure-with-icon">
                <Droplets size={15} strokeWidth={1.8} aria-hidden="true" />
                <span className="mono nowrap">{selectedHour.humidityPct}% RH</span>
              </span>
            )}
          </div>
          <p className="inspector-caption">{selectedHour.note}</p>
        </div>
      )}
    </section>
  );
}
