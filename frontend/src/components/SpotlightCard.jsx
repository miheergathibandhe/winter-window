import { useRef } from 'react';
import { ArrowUpRight, Eye, Wind } from 'lucide-react';

function formatWindow(label) {
  return label.replace(/\s+-\s+/g, ' – ');
}

export default function SpotlightCard({ bestWindow, nowWindow, cityName, verdictCode }) {
  const cardRef = useRef(null);

  const score = bestWindow?.windowScore ?? null;
  const scoreTone =
    score === null ? 'missing' : score >= 80 ? 'good' : score >= 60 ? 'cautious' : 'bad';

  const visDelta =
    bestWindow && nowWindow && bestWindow.startIndex !== nowWindow.startIndex
      ? bestWindow.avgVisibilityKm - nowWindow.avgVisibilityKm
      : null;
  const pmDelta =
    bestWindow && nowWindow && bestWindow.startIndex !== nowWindow.startIndex
      ? Math.round(bestWindow.avgPm25 - nowWindow.avgPm25)
      : null;

  function handlePointerMove(e) {
    const el = cardRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    el.style.setProperty('--mx', `${e.clientX - rect.left}px`);
    el.style.setProperty('--my', `${e.clientY - rect.top}px`);
  }

  const cityLabel = cityName ? cityName.replace(' -> ', ' → ') : '';

  return (
    <aside
      ref={cardRef}
      onMouseMove={handlePointerMove}
      className={`window-ticket sheen-surface tone-${scoreTone}`}
      aria-label="Recommended 2-hour window"
    >
      <div className="ticket-topline">
        <span className="ticket-kicker">
          {verdictCode === 'no_clean_window' ? 'Least-bad 2-hour slot' : 'Recommended 2-hour window'}
        </span>
        <span className={`window-score-tag mono tone-${scoreTone}`}>
          {score !== null ? `${score} / 100` : 'No slot'}
        </span>
      </div>

      {bestWindow ? (
        <>
          <div className="ticket-main">
            <div
              className={`score-dial tone-${scoreTone}`}
              style={{ '--score': score }}
              role="img"
              aria-label={`Window score ${score} out of 100`}
            >
              <div className="score-dial-inner">
                <span className="score-dial-value">{score}</span>
                <span className="score-dial-label">score</span>
              </div>
            </div>

            <div className="ticket-window">
              <span className="ticket-city">{cityLabel}</span>
              <span className="ticket-caption">
                {verdictCode === 'no_clean_window'
                  ? 'The least-bad window in the next 12 hours'
                  : 'The cleanest window in the next 12 hours'}
              </span>
            </div>
          </div>

          <div className="ticket-time">{formatWindow(bestWindow.label)}</div>
          <div className="ticket-time-caption">Best 2-hour window · Indian Standard Time</div>

          <dl className="ticket-stats">
            <div className="ticket-stat">
              <dt>
                <Eye size={14} strokeWidth={1.8} aria-hidden="true" />
                <span>Visibility</span>
              </dt>
              <dd>
                <span className="mono">{bestWindow.avgVisibilityKm.toFixed(1)}</span>
                <small>km</small>
              </dd>
            </div>
            <div className="ticket-stat">
              <dt>
                <Wind size={14} strokeWidth={1.8} aria-hidden="true" />
                <span>PM2.5</span>
              </dt>
              <dd>
                <span className="mono">{Math.round(bestWindow.avgPm25)}</span>
                <small>µg/m³</small>
              </dd>
            </div>
          </dl>

          {visDelta !== null && pmDelta !== null && (
            <div className="delta-strip">
              <span className="delta-label">
                <ArrowUpRight size={14} strokeWidth={1.9} aria-hidden="true" />
                vs leaving now
              </span>
              <strong className="mono">
                {visDelta >= 0 ? '+' : '−'}
                {Math.abs(visDelta).toFixed(1)} km
                {' · '}
                {pmDelta > 0 ? '+' : '−'}
                {Math.abs(pmDelta)} µg/m³
              </strong>
            </div>
          )}
        </>
      ) : (
        <div className="ticket-empty">
          <span className="ticket-empty-mark" aria-hidden="true">—</span>
          <p>Not enough consecutive forecast hours to rank a 2-hour slot.</p>
        </div>
      )}
    </aside>
  );
}
