import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ArrowLeftRight,
  Clock,
  MapPin,
  RefreshCw,
  Route,
  Search,
  Send,
} from 'lucide-react';
import { fetchBoard, fetchForecast, fetchHealth } from './api';
import AlertsCard from './components/AlertsCard';
import CitySearchInput from './components/CitySearchInput';
import LiveIndiaBoard from './components/LiveIndiaBoard';
import ReferenceTabs from './components/ReferenceTabs';
import SpotlightCard from './components/SpotlightCard';
import TelemetryChart from './components/TelemetryChart';

const QUICK_PICKS = [
  { label: 'Delhi', mode: 'single', city: 'Delhi' },
  { label: 'Lucknow', mode: 'single', city: 'Lucknow' },
  { label: 'Kanpur', mode: 'single', city: 'Kanpur' },
  { label: 'Delhi → Chandigarh', mode: 'corridor', city: 'Delhi', destCity: 'Chandigarh', travelHours: 3 },
  { label: 'Kanpur → Lucknow', mode: 'corridor', city: 'Kanpur', destCity: 'Lucknow', travelHours: 2 },
  { label: 'Bengaluru', mode: 'single', city: 'Bengaluru' },
];

const VERDICT_TONE = {
  leave_now: 'good',
  wait: 'cautious',
  no_clean_window: 'bad',
  insufficient_data: 'missing',
};

function formatTimeStamp(isoString) {
  if (!isoString) return '';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return (
    date.toLocaleTimeString('en-IN', {
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
      timeZone: 'Asia/Kolkata',
    }) + ' IST'
  );
}

function formatAge(seconds) {
  if (!seconds || seconds < 60) return 'just now';
  return `${Math.round(seconds / 60)}m ago`;
}

function formatCacheBackend(backend) {
  if (backend?.startsWith('dynamodb:')) return 'AWS · DynamoDB cache';
  if (backend === 'local-memory') return 'Local preview · in-memory cache';
  return 'Cache source unavailable';
}

function formatLocationLabel(location) {
  if (!location) return '';
  const name = location.name.replace(' -> ', ' → ');
  if (!location.admin1 || location.admin1.toLowerCase() === location.name.toLowerCase()) {
    return name;
  }
  return `${name} · ${location.admin1}`;
}

function formatClockRange(text) {
  return text.replace(/(\d{1,2}:\d{2})\s*[-–]\s*(\d{1,2}:\d{2})/g, '$1 – $2');
}

function splitHeadline(headline = '') {
  const trimmed = headline.trim();
  const parenthetical = trimmed.match(/^(.*?)\s*\(([^()]*)\)$/);
  if (parenthetical && /\d{1,2}:\d{2}/.test(parenthetical[2])) {
    return { lead: parenthetical[1], accent: `(${formatClockRange(parenthetical[2])})` };
  }
  const timeTail = trimmed.match(/^(.*?)\s+(\d{1,2}:\d{2}\s*[-–]\s*\d{1,2}:\d{2})$/);
  if (timeTail) {
    return { lead: timeTail[1], accent: formatClockRange(timeTail[2]) };
  }
  return { lead: trimmed, accent: '' };
}

export default function App() {
  const params = new URLSearchParams(window.location.search);
  const initialCity = params.get('city') || 'Delhi';
  const initialDest = params.get('destCity') || 'Chandigarh';
  const initialMode = params.get('destCity') ? 'corridor' : 'single';

  const [mode, setMode] = useState(initialMode);
  const [cityInput, setCityInput] = useState(initialCity);
  const [destInput, setDestInput] = useState(initialDest);
  const [travelHours, setTravelHours] = useState(2);

  const [demoMissing, setDemoMissing] = useState(false);
  const [demoDivergence, setDemoDivergence] = useState(false);

  const [activeSelection, setActiveSelection] = useState(
    initialMode === 'corridor'
      ? { city: initialCity, destCity: initialDest, travelHours: 2 }
      : { city: initialCity }
  );

  const [forecast, setForecast] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [board, setBoard] = useState(null);
  const [boardLoading, setBoardLoading] = useState(true);
  const [serviceStatus, setServiceStatus] = useState(null);
  const forecastRequestRef = useRef(null);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((status) => {
        if (active) setServiceStatus(status);
      })
      .catch(() => {
        if (active) setServiceStatus({ status: 'unavailable' });
      });
    return () => {
      active = false;
    };
  }, []);

  const loadForecast = useCallback(
    async (selection, { missing = demoMissing, divergence = demoDivergence, forceRefresh = false } = {}) => {
      forecastRequestRef.current?.abort();
      const controller = new AbortController();
      forecastRequestRef.current = controller;
      setLoading(true);
      setError('');
      try {
        const data = await fetchForecast({
          ...selection,
          demoMissing: missing,
          demoDivergence: divergence,
          forceRefresh,
          signal: controller.signal,
        });
        if (!controller.signal.aborted) setForecast(data);
      } catch (err) {
        if (!controller.signal.aborted) setError(err.message || 'Unable to load forecast');
      } finally {
        if (!controller.signal.aborted) {
          if (forecastRequestRef.current === controller) forecastRequestRef.current = null;
          setLoading(false);
        }
      }
    },
    [demoMissing, demoDivergence]
  );

  const loadBoard = useCallback(async (forceRefresh = false) => {
    setBoardLoading(true);
    try {
      const data = await fetchBoard(forceRefresh);
      setBoard(data);
    } catch {
      // Keep main forecast panel usable even if board refresh fails.
    } finally {
      setBoardLoading(false);
    }
  }, []);

  useEffect(() => {
    loadForecast(activeSelection, { missing: demoMissing, divergence: demoDivergence });
    return () => forecastRequestRef.current?.abort();
  }, [activeSelection, demoMissing, demoDivergence, loadForecast]);

  useEffect(() => {
    const timer = setTimeout(() => loadBoard(false), 350);
    return () => clearTimeout(timer);
  }, [loadBoard]);

  function handleSubmit(e) {
    e.preventDefault();
    if (!cityInput.trim()) return;
    if (mode === 'corridor' && destInput.trim()) {
      setActiveSelection({
        city: cityInput.trim(),
        destCity: destInput.trim(),
        travelHours,
      });
    } else {
      setActiveSelection({ city: cityInput.trim() });
    }
  }

  function handleSwapRoute() {
    const nextOrigin = destInput;
    const nextDest = cityInput;
    setCityInput(nextOrigin);
    setDestInput(nextDest);
    if (nextOrigin.trim() && nextDest.trim()) {
      setActiveSelection({
        city: nextOrigin.trim(),
        destCity: nextDest.trim(),
        travelHours,
      });
    }
  }

  function handleQuickPick(pick) {
    setMode(pick.mode);
    setCityInput(pick.city);
    if (pick.mode === 'corridor') {
      setDestInput(pick.destCity);
      setTravelHours(pick.travelHours);
      setActiveSelection({
        city: pick.city,
        destCity: pick.destCity,
        travelHours: pick.travelHours,
      });
    } else {
      setActiveSelection({ city: pick.city });
    }
  }

  const verdict = forecast?.verdict;
  const verdictTone = VERDICT_TONE[verdict?.code] || 'cautious';
  const calibration = forecast?.calibration;
  const fog = forecast?.fogPersistence;
  const headline = verdict ? splitHeadline(verdict.headline) : null;
  const cacheBackend = forecast?.cache?.backend;
  const sourceTone =
    cacheBackend === 'local-memory'
      ? 'is-local'
      : cacheBackend?.startsWith('dynamodb:')
        ? 'is-aws'
        : 'is-unknown';

  return (
    <div className="app-shell">
      <section className="hero" aria-label="Current forecast verdict">
        <div className="hero-atmosphere" aria-hidden="true">
          <span className="aurora aurora-teal" />
          <span className="aurora aurora-blue" />
          <span className="aurora aurora-amber" />
          <span className="hero-stars" />
          <span className="hero-horizon" />
        </div>

        <div className="hero-inner">
          <header className="top-nav">
            <a className="brand" href="/" aria-label="Winter Window home">
              <span className="brand-mark" aria-hidden="true">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
                  <rect x="3" y="4" width="18" height="16" rx="4" stroke="currentColor" strokeWidth="1.6" />
                  <path d="M3 14.5h18" stroke="currentColor" strokeWidth="1.6" />
                  <circle cx="15.5" cy="9.4" r="2" fill="#f2b26b" />
                  <path d="M7 17.2h5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
                </svg>
              </span>
              <span className="brand-text">
                <span className="brand-name">
                  Winter <em>Window</em>
                </span>
                <span className="brand-tagline">Fog &amp; PM2.5 departure planner</span>
              </span>
            </a>

            <div className="nav-actions">
              <span className="nav-live">
                <i aria-hidden="true" />
                12-hour outlook · IST
              </span>
              <div className="mode-switch" role="group" aria-label="Planning mode">
                <button
                  type="button"
                  className={mode === 'single' ? 'is-active' : ''}
                  aria-pressed={mode === 'single'}
                  onClick={() => {
                    setMode('single');
                    if (cityInput.trim()) setActiveSelection({ city: cityInput.trim() });
                  }}
                >
                  Single city
                </button>
                <button
                  type="button"
                  className={mode === 'corridor' ? 'is-active' : ''}
                  aria-pressed={mode === 'corridor'}
                  onClick={() => {
                    setMode('corridor');
                    if (cityInput.trim() && destInput.trim()) {
                      setActiveSelection({
                        city: cityInput.trim(),
                        destCity: destInput.trim(),
                        travelHours,
                      });
                    }
                  }}
                >
                  <Route size={15} strokeWidth={1.8} aria-hidden="true" />
                  <span>Route</span>
                </button>
              </div>
            </div>
          </header>

          <div className="hero-body">
            {loading && !forecast && (
              <div className="hero-grid hero-skeleton" aria-busy="true" aria-label="Loading forecast">
                <div className="hero-copy">
                  <div className="sk sk-pill" />
                  <div className="sk sk-title" />
                  <div className="sk sk-title short" />
                  <div className="sk sk-copy" />
                  <div className="sk sk-copy short" />
                  <div className="sk-metrics">
                    <div className="sk sk-metric" />
                    <div className="sk sk-metric" />
                    <div className="sk sk-metric" />
                  </div>
                </div>
                <div className="sk-ticket">
                  <div className="sk sk-small" />
                  <div className="sk sk-dial" />
                  <div className="sk sk-time" />
                  <div className="sk sk-tile" />
                </div>
              </div>
            )}

            {!loading && !forecast && (
              <div className="hero-fallback">
                <h1>Forecast unavailable</h1>
                <p>Search for another Indian city below, or retry the request.</p>
              </div>
            )}

            {forecast && (
              <div className="hero-grid">
                <div className="hero-copy">
                  <div className="verdict-status-line">
                    <span className={`status-pill tone-${verdictTone}`}>
                      <span className="status-dot" aria-hidden="true" />
                      {verdict.actionLabel}
                    </span>
                    <span className="location-label">
                      <MapPin size={14} strokeWidth={1.8} aria-hidden="true" />
                      {formatLocationLabel(forecast.location)}
                    </span>
                  </div>

                  <h1 className="verdict-title">
                    <span>{headline.lead}</span>
                    {headline.accent && <em>{headline.accent}</em>}
                  </h1>

                  <p className="verdict-summary">{verdict.reason}</p>

                  {forecast.routeInfo?.gridNote && (
                    <p className="grid-warning">{forecast.routeInfo.gridNote}</p>
                  )}

                  <div className="hero-meta">
                    <span className={`source-badge ${sourceTone}`}>
                      {formatCacheBackend(forecast.cache?.backend)}
                    </span>
                    <span className="freshness">
                      <span className={`live-dot ${forecast.cache.hit ? '' : 'is-fresh'}`} aria-hidden="true" />
                      <span className="mono">
                        {forecast.cache.hit ? `Cached ${formatAge(forecast.cache.ageSeconds)}` : 'Fresh model fetch'} · {formatTimeStamp(forecast.fetchedAt)}
                      </span>
                    </span>
                    <button
                      type="button"
                      className="ghost-btn on-dark with-icon"
                      onClick={() => loadForecast(activeSelection, { forceRefresh: true })}
                      disabled={loading}
                    >
                      <RefreshCw size={14} strokeWidth={1.8} className={loading ? 'spin' : ''} aria-hidden="true" />
                      <span>{loading ? 'Refreshing' : 'Refresh'}</span>
                    </button>
                  </div>

                  <dl className="hero-metrics">
                    <div className="hero-metric">
                      <dt>Ground anchor</dt>
                      <dd className="hero-metric-value">
                        {calibration?.applied ? `${calibration.divergenceRatio}× anchored` : 'CAMS 45 km'}
                      </dd>
                      <dd className="hero-metric-detail">{calibration?.note}</dd>
                    </div>

                    <div className="hero-metric">
                      <dt>Fog persistence</dt>
                      <dd className="hero-metric-value">
                        <span className="mono nowrap">{fog?.windSpeedKmh ?? '—'} km/h</span>
                        <span className="metric-sep" aria-hidden="true">·</span>
                        <span className="mono nowrap">{fog?.humidityPct ?? '—'}% RH</span>
                      </dd>
                      <dd className="hero-metric-detail">{fog?.summary}</dd>
                    </div>

                    <div className="hero-metric">
                      <dt>Coverage</dt>
                      <dd className="hero-metric-value">
                        {forecast.summary.validHours}/{forecast.summary.totalHours} hours scored
                      </dd>
                      <dd className="hero-metric-detail">
                        {forecast.summary.excludedHours > 0
                          ? `${forecast.summary.excludedHours} excluded for missing data`
                          : 'All upcoming IST hours scored'}
                      </dd>
                    </div>
                  </dl>
                </div>

                <SpotlightCard
                  bestWindow={verdict.bestWindow}
                  nowWindow={verdict.nowWindow}
                  cityName={forecast.location.name}
                  verdictCode={verdict.code}
                />
              </div>
            )}
          </div>
        </div>
      </section>

      <div className="search-dock-wrap">
        <div className="search-dock">
          <form className="search-row" role="search" aria-label="Find a city or route" onSubmit={handleSubmit}>
            <div className={`city-fields ${mode === 'corridor' ? 'is-route' : ''}`}>
              <CitySearchInput
                id="origin-city"
                label={mode === 'corridor' ? 'Origin city' : 'Search city'}
                value={cityInput}
                placeholder={mode === 'corridor' ? 'Origin city' : 'Search Indian city'}
                onChange={setCityInput}
                onSelect={(item) => {
                  setCityInput(item.name);
                  if (mode === 'single') {
                    setActiveSelection({
                      lat: item.latitude,
                      lon: item.longitude,
                      name: item.name,
                      admin1: item.admin1 || '',
                    });
                  }
                }}
              />

              {mode === 'corridor' && (
                <>
                  <button
                    type="button"
                    className="icon-btn"
                    onClick={handleSwapRoute}
                    title="Swap origin and destination"
                    aria-label="Swap origin and destination"
                  >
                    <ArrowLeftRight size={17} strokeWidth={1.8} aria-hidden="true" />
                  </button>

                  <CitySearchInput
                    id="dest-city"
                    label="Destination city"
                    value={destInput}
                    placeholder="Destination city"
                    onChange={setDestInput}
                    onSelect={(item) => setDestInput(item.name)}
                  />
                </>
              )}
            </div>

            {mode === 'corridor' && (
              <div className="duration-select">
                <Clock size={16} strokeWidth={1.8} aria-hidden="true" />
                <select
                  aria-label="Estimated travel duration"
                  value={travelHours}
                  onChange={(e) => setTravelHours(Number(e.target.value))}
                >
                  <option value={1}>+1h trip</option>
                  <option value={2}>+2h trip</option>
                  <option value={3}>+3h trip</option>
                  <option value={4}>+4h trip</option>
                </select>
              </div>
            )}

            <button type="submit" className="primary-btn" disabled={loading || !cityInput.trim()}>
              {loading ? (
                <RefreshCw size={16} strokeWidth={2} className="spin" aria-hidden="true" />
              ) : mode === 'corridor' ? (
                <Route size={16} strokeWidth={2} aria-hidden="true" />
              ) : (
                <Search size={16} strokeWidth={2} aria-hidden="true" />
              )}
              <span>{loading ? 'Checking' : mode === 'corridor' ? 'Rank route' : 'Check window'}</span>
            </button>
          </form>

          <div className="dock-footer">
            <div className="quick-links" role="group" aria-label="Quick city and route picks">
              <span className="quick-label">Try</span>
              {QUICK_PICKS.map((pick) => {
                const isSelected =
                  forecast?.mode === pick.mode &&
                  (pick.mode === 'single'
                    ? forecast?.location?.name?.toLowerCase() === pick.city.toLowerCase()
                    : forecast?.routeInfo?.originName?.toLowerCase() === pick.city.toLowerCase() &&
                      forecast?.routeInfo?.destinationName?.toLowerCase() === pick.destCity.toLowerCase());
                return (
                  <button
                    key={pick.label}
                    type="button"
                    className={`quick-tag ${isSelected ? 'is-active' : ''}`}
                    onClick={() => handleQuickPick(pick)}
                  >
                    {pick.label}
                  </button>
                );
              })}
            </div>

            <p className="forecast-note">
              <Send size={12} strokeWidth={2} aria-hidden="true" />
              Modeled forecast guidance — not a safety guarantee
            </p>
          </div>
        </div>
      </div>

      <main className="main-content">
        {error && !forecast && (
          <div className="surface-card error-block" role="alert">
            <h2>Forecast unavailable</h2>
            <p>{error}</p>
            <button
              type="button"
              className="primary-btn"
              onClick={() => loadForecast(activeSelection, { forceRefresh: true })}
            >
              <RefreshCw size={16} strokeWidth={2} aria-hidden="true" />
              <span>Retry forecast</span>
            </button>
          </div>
        )}

        {error && forecast && (
          <div className="inline-error" role="alert">
            <span>{error}</span>
            <button
              type="button"
              className="text-link"
              onClick={() => loadForecast(activeSelection, { forceRefresh: true })}
            >
              Try again
            </button>
          </div>
        )}

        {forecast && (
          <div className="workspace-grid">
            <div className="workspace-main">
              <TelemetryChart
                key={`${forecast.location.name}-${forecast.fetchedAt}-${forecast.summary.demoMissingApplied}-${forecast.summary.demoDivergenceApplied}`}
                hours={forecast.hours}
                bestWindow={verdict.bestWindow}
                summary={forecast.summary}
                calibration={calibration}
                mode={forecast.mode}
                routeInfo={forecast.routeInfo}
                demoMissing={demoMissing}
                demoDivergence={demoDivergence}
                onToggleDemoMissing={() => setDemoMissing((v) => !v)}
                onToggleDemoDivergence={() => setDemoDivergence((v) => !v)}
              />

              <ReferenceTabs
                rankedWindows={forecast.rankedWindows}
                formula={forecast.formula}
                sources={forecast.sources}
                location={forecast.location}
              />
            </div>

            <aside className="workspace-rail" aria-label="Alerts and India snapshot">
              <AlertsCard cityName={forecast.location.name} snsConfigured={serviceStatus?.snsConfigured} />

              <LiveIndiaBoard
                board={board}
                loading={boardLoading}
                activeCityName={forecast.location.name}
                onRefreshBoard={() => loadBoard(true)}
                onSelectCity={(cityObj) => {
                  setMode('single');
                  setCityInput(cityObj.name);
                  setActiveSelection({
                    lat: cityObj.latitude,
                    lon: cityObj.longitude,
                    name: cityObj.name,
                    admin1: cityObj.admin1 || '',
                  });
                }}
              />
            </aside>
          </div>
        )}
      </main>

      <footer className="site-footer">
        <span>Winter Window · Modeled guidance for smarter winter departures.</span>
        <span className="mono">OPEN-METEO · OPENAQ · AWS</span>
      </footer>
    </div>
  );
}
