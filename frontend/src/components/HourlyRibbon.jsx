import { useState } from 'react';

const BAND_LABELS = {
  good: 'Good',
  cautious: 'Cautious',
  bad: 'Poor',
  missing: 'Missing',
};

function getScoreTone(hour) {
  if (hour.status === 'missing') return 'missing';
  if (hour.score >= 80) return 'good';
  if (hour.score >= 60) return 'cautious';
  return 'bad';
}

export default function HourlyRibbon({ hours, bestWindow, summary }) {
  const initialIndex =
    bestWindow?.startIndex ?? hours.findIndex((h) => h.status === 'ok');
  const [selectedIndex, setSelectedIndex] = useState(initialIndex >= 0 ? initialIndex : 0);

  const selectedHour = hours[selectedIndex] || hours[0];

  return (
    <section className="panel" aria-labelledby="timeline-heading">
      <div className="panel-header">
        <div>
          <h2 id="timeline-heading" className="panel-title">
            Next 12 hours (IST)
          </h2>
          <p className="panel-subtitle">
            {summary.validHours} scored · {summary.excludedHours} excluded for missing data · Best 2-hour slot highlighted
          </p>
        </div>
        {bestWindow && (
          <div className="best-slot-pill">
            Best 2h window: <span className="mono">{bestWindow.label}</span> ({bestWindow.windowScore}/100)
          </div>
        )}
      </div>

      <div className="ribbon-scroll">
        <div className="ribbon-grid" role="list" aria-label="Hourly forecast timeline">
          {hours.map((hour) => {
            const tone = getScoreTone(hour);
            const isSelected = selectedHour && selectedHour.index === hour.index;
            const barHeight = hour.status === 'missing' ? 18 : Math.max(18, hour.score);

            return (
              <button
                key={hour.time}
                type="button"
                role="listitem"
                onClick={() => setSelectedIndex(hour.index)}
                className={[
                  'hour-card',
                  `tone-${tone}`,
                  hour.isBestWindow ? 'is-best-window' : '',
                  isSelected ? 'is-selected' : '',
                ]
                  .filter(Boolean)
                  .join(' ')}
                aria-pressed={isSelected}
              >
                <div className="hour-card-top">
                  <span className="hour-time mono">{hour.hourLabel}</span>
                  {hour.isBestWindow && <span className="best-dot" title="Best 2-hour window">★</span>}
                </div>

                <div className="bar-track" aria-hidden="true">
                  <div
                    className={`bar-fill tone-${tone}`}
                    style={{ height: `${barHeight}%` }}
                  />
                </div>

                <div className="hour-score mono">
                  {hour.status === 'missing' ? 'N/A' : hour.score}
                </div>

                <div className="hour-metrics">
                  <span>{hour.visibilityKm !== null ? `${hour.visibilityKm.toFixed(1)} km` : '— km'}</span>
                  <span>{hour.pm25 !== null ? `${Math.round(hour.pm25)} PM` : '— PM'}</span>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {selectedHour && (
        <div className="hour-inspector" aria-live="polite">
          <div className="inspector-main">
            <span className="inspector-time mono">{selectedHour.hourLabel} IST</span>
            {selectedHour.status === 'missing' ? (
              <span className="inspector-badge tone-missing">Excluded · Missing data</span>
            ) : (
              <span className={`inspector-badge tone-${getScoreTone(selectedHour)}`}>
                Score {selectedHour.score}/100
              </span>
            )}
            {selectedHour.isBestWindow && (
              <span className="inspector-badge tone-best">Inside recommended 2h window</span>
            )}
          </div>
          <div className="inspector-details">
            <span>
              Visibility:{' '}
              <strong className="mono">
                {selectedHour.visibilityKm !== null ? `${selectedHour.visibilityKm.toFixed(2)} km` : 'Missing'}
              </strong>{' '}
              ({BAND_LABELS[selectedHour.visibilityBand]})
            </span>
            <span>
              PM2.5:{' '}
              <strong className="mono">
                {selectedHour.pm25 !== null ? `${selectedHour.pm25.toFixed(1)} µg/m³` : 'Missing'}
              </strong>{' '}
              ({BAND_LABELS[selectedHour.pm25Band]})
            </span>
            <span className="inspector-note">{selectedHour.note}</span>
          </div>
        </div>
      )}
    </section>
  );
}
