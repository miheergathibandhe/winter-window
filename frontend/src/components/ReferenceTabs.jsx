import { useState } from 'react';

const BAND_ORDER = ['good', 'cautious', 'bad'];
const BAND_LABEL = { good: 'Good', cautious: 'Cautious', bad: 'Poor' };

function formatWindow(label) {
  return (label || '—').replace(/\s+-\s+/g, ' – ');
}

export default function ReferenceTabs({ rankedWindows, formula, sources, location }) {
  const [activeTab, setActiveTab] = useState('windows');

  if (!formula || !sources) return null;

  return (
    <section className="surface-card reference-card" aria-label="Window ranking, scoring rules, and data sources">
      <div className="reference-head">
        <div>
          <h2 className="section-title display-title">Behind the number</h2>
          <p className="section-sub">How 2-hour windows are scored, plus the data underneath.</p>
        </div>
        <span className="mono ref-coords">
          {location.latitude}, {location.longitude} · {location.timezone}
        </span>
      </div>

      <div className="reference-toolbar">
        <div className="segmented-control" role="tablist" aria-label="Reference views">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'windows'}
            className={activeTab === 'windows' ? 'is-active' : ''}
            onClick={() => setActiveTab('windows')}
          >
            Ranked windows
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'matrix'}
            className={activeTab === 'matrix' ? 'is-active' : ''}
            onClick={() => setActiveTab('matrix')}
          >
            Scoring matrix
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'sources'}
            className={activeTab === 'sources' ? 'is-active' : ''}
            onClick={() => setActiveTab('sources')}
          >
            Sources &amp; caveats
          </button>
        </div>
      </div>

      <div className="reference-panel" role="tabpanel">
        {activeTab === 'windows' && (
          <div className="ranked-table-wrap">
            {rankedWindows && rankedWindows.length > 0 ? (
              <table className="ranked-table">
                <thead>
                  <tr>
                    <th>2-hour slot (IST)</th>
                    <th>Window score</th>
                    <th>Avg score</th>
                    <th>Avg visibility</th>
                    <th>Avg PM2.5</th>
                  </tr>
                </thead>
                <tbody>
                  {rankedWindows.map((w, idx) => (
                    <tr key={w.label} className={idx === 0 ? 'is-top-row' : ''}>
                      <td className="mono">
                        <span className="rank-index" aria-hidden="true">{idx + 1}</span>
                        {formatWindow(w.label)}
                      </td>
                      <td className="mono">
                        <strong>{w.windowScore}/100</strong>
                      </td>
                      <td className="mono">{w.avgScore}</td>
                      <td className="mono">{w.avgVisibilityKm.toFixed(1)} km</td>
                      <td className="mono">{Math.round(w.avgPm25)} µg/m³</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="empty-ref">No consecutive 2-hour windows available.</p>
            )}
          </div>
        )}

        {activeTab === 'matrix' && (
          <div className="matrix-tab-grid">
            <div>
              <div className="band-legend">
                <div>
                  <h3>Visibility</h3>
                  <ul>
                    <li><span className="dot good" /> Good <span className="mono">{formula.visibilityKm.good}</span></li>
                    <li><span className="dot cautious" /> Cautious <span className="mono">{formula.visibilityKm.cautious}</span></li>
                    <li><span className="dot bad" /> Poor <span className="mono">{formula.visibilityKm.bad}</span></li>
                  </ul>
                </div>
                <div>
                  <h3>PM2.5 (µg/m³)</h3>
                  <ul>
                    <li><span className="dot good" /> Good <span className="mono">{formula.pm25UgM3.good}</span></li>
                    <li><span className="dot cautious" /> Cautious <span className="mono">{formula.pm25UgM3.cautious}</span></li>
                    <li><span className="dot bad" /> Poor <span className="mono">{formula.pm25UgM3.bad}</span></li>
                  </ul>
                </div>
              </div>
              <div className="rule-notes">
                <p><strong>2-hour window:</strong> {formula.windowRule}</p>
                <p><strong>Corridor shift:</strong> {formula.corridorRule}</p>
                <p><strong>Ground anchor:</strong> {formula.calibrationRule}</p>
                <p><strong>Missing data:</strong> {formula.missingRule}</p>
              </div>
            </div>

            <div className="matrix-wrap">
              <table className="matrix-table">
                <thead>
                  <tr>
                    <th>Visibility \ PM2.5</th>
                    {BAND_ORDER.map((pmBand) => (
                      <th key={pmBand} scope="col">{BAND_LABEL[pmBand]}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {BAND_ORDER.map((visBand) => (
                    <tr key={visBand}>
                      <th scope="row">{BAND_LABEL[visBand]}</th>
                      {BAND_ORDER.map((pmBand) => {
                        const val = formula.matrix?.[visBand]?.[pmBand];
                        const tone = val >= 80 ? 'good' : val >= 60 ? 'cautious' : 'bad';
                        return (
                          <td key={pmBand} className={`mono cell-${tone}`}>
                            {val}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {activeTab === 'sources' && (
          <div className="sources-tab">
            <dl className="source-dl">
              <div>
                <dt>Geocoding</dt>
                <dd>{sources.geocoding}</dd>
              </div>
              <div>
                <dt>Visibility, wind and humidity</dt>
                <dd>{sources.visibility}</dd>
              </div>
              <div>
                <dt>PM2.5 forecast model</dt>
                <dd>{sources.airQuality}</dd>
              </div>
              <div>
                <dt>Ground station calibration</dt>
                <dd>{sources.groundSensor}</dd>
              </div>
            </dl>
            <div className="caveat-note">
              <strong>Regional grid note:</strong> {sources.caveat}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
