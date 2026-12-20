import { RefreshCw } from 'lucide-react';

const TONE_CLASS = {
  leave_now: 'good',
  wait: 'cautious',
  no_clean_window: 'bad',
  insufficient_data: 'missing',
};

function formatWindow(label) {
  return (label || '—').replace(/\s+-\s+/g, ' – ');
}

function formatAge(seconds) {
  if (seconds === null || seconds === undefined) return '';
  if (seconds < 60) return 'just now';
  return `${Math.round(seconds / 60)}m ago`;
}

export default function LiveIndiaBoard({ board, loading, onSelectCity, onRefreshBoard, activeCityName }) {
  const syncedLabel = board?.cache ? formatAge(board.cache.ageSeconds) : '';
  const cacheLabel = board?.cache?.backend?.startsWith('dynamodb:')
    ? 'AWS DynamoDB snapshot'
    : board?.cache?.backend === 'local-memory'
      ? 'Local memory snapshot'
      : 'Source unavailable';

  return (
    <section className="surface-card ledger-card" aria-labelledby="board-heading">
      <div className="section-head compact board-head">
        <div>
          <h2 id="board-heading" className="section-title display-title">
            Across India
          </h2>
          <p className="section-sub">
            {board?.cities
              ? `${board.cities.length} cities${syncedLabel ? ` · synced ${syncedLabel}` : ''} · ${cacheLabel}`
              : 'Loading city snapshot…'}
          </p>
        </div>

        <button
          type="button"
          className="ghost-btn with-icon"
          onClick={onRefreshBoard}
          disabled={loading}
        >
          <RefreshCw size={14} strokeWidth={1.8} className={loading ? 'spin' : ''} aria-hidden="true" />
          <span>{loading ? 'Syncing' : 'Refresh list'}</span>
        </button>
      </div>

      {loading && !board && (
        <div className="ledger-list" aria-busy="true" aria-label="Loading city snapshot">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div key={idx} className="ledger-row skeleton-row" />
          ))}
        </div>
      )}

      {board?.cities && (
        <div className="ledger-list" role="list" aria-label="Pre-warmed Indian cities">
          {board.cities.map((item, index) => {
            const tone = TONE_CLASS[item.verdictCode] || 'cautious';
            const score = item.bestWindowScore ?? 0;
            const isActive = activeCityName?.toLowerCase() === item.name.toLowerCase();
            const pmLabel = item.pm25 !== null && item.pm25 !== undefined ? ` · PM ${Math.round(item.pm25)}` : '';
            return (
              <div key={item.name} role="listitem">
                <button
                  type="button"
                  className={`ledger-row ${isActive ? 'is-active' : ''}`}
                  onClick={() => onSelectCity(item)}
                  aria-current={isActive ? 'true' : undefined}
                  aria-label={`${item.name}: best window ${formatWindow(item.bestWindowLabel)}, score ${score} out of 100`}
                >
                  <span className="ledger-rank mono" aria-hidden="true">
                    {String(index + 1).padStart(2, '0')}
                  </span>

                  <span className="ledger-city-block">
                    <span className="ledger-city">{item.name}</span>
                    <span className="ledger-slot mono">
                      {formatWindow(item.bestWindowLabel)}
                      {pmLabel}
                    </span>
                  </span>

                  <span className="ledger-meter" aria-hidden="true">
                    <span className="ledger-bar-wrap">
                      <span
                        className={`ledger-bar tone-${tone}`}
                        style={{ width: `${Math.max(10, score)}%` }}
                      />
                    </span>
                    <span className={`board-score mono tone-${tone}`}>{score}</span>
                  </span>
                </button>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
