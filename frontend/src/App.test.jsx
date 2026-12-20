// @vitest-environment jsdom

import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';
import { fetchBoard, fetchForecast, fetchHealth } from './api';

vi.mock('./api', () => ({
  fetchBoard: vi.fn(),
  fetchCities: vi.fn(),
  fetchForecast: vi.fn(),
  fetchHealth: vi.fn(),
}));

vi.mock('./components/AlertsCard', () => ({ default: () => null }));
vi.mock('./components/LiveIndiaBoard', () => ({ default: () => null }));
vi.mock('./components/ReferenceTabs', () => ({ default: () => null }));
vi.mock('./components/SpotlightCard', () => ({ default: () => null }));
vi.mock('./components/TelemetryChart', () => ({ default: () => null }));

function forecastFor(city) {
  return {
    mode: 'single',
    location: { name: city, admin1: '', latitude: 28.6, longitude: 77.2 },
    fetchedAt: '2026-01-01T08:00:00+05:30',
    verdict: {
      code: 'wait',
      actionLabel: 'Wait for a clearer window',
      headline: `${city} outlook`,
      reason: 'Conditions are being monitored.',
      bestWindow: {},
      nowWindow: {},
    },
    calibration: { applied: false, note: 'No recent ground reading' },
    fogPersistence: { windSpeedKmh: 5, humidityPct: 80, summary: 'Light fog risk' },
    cache: { backend: 'local-memory', hit: false, ageSeconds: 0 },
    summary: {
      validHours: 12,
      totalHours: 12,
      excludedHours: 0,
      demoMissingApplied: false,
      demoDivergenceApplied: false,
    },
    hours: [],
  };
}

function deferred() {
  let resolve;
  const promise = new Promise((resolvePromise) => {
    resolve = resolvePromise;
  });
  return { promise, resolve };
}

describe('forecast request ordering', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState({}, '', '/');
    fetchBoard.mockResolvedValue({});
    fetchHealth.mockResolvedValue({ status: 'ok' });
  });

  it('does not let an older city forecast replace the latest selection', async () => {
    const requests = [];
    fetchForecast.mockImplementation((options) => {
      const request = deferred();
      requests.push({ ...request, signal: options.signal });
      return request.promise;
    });

    render(<App />);
    await act(async () => {
      requests[0].resolve(forecastFor('Delhi'));
    });
    await screen.findByRole('heading', { name: 'Delhi outlook' });

    fireEvent.click(screen.getByRole('button', { name: 'Lucknow' }));
    await waitFor(() => expect(requests).toHaveLength(2));
    fireEvent.click(screen.getByRole('button', { name: 'Kanpur' }));
    await waitFor(() => expect(requests).toHaveLength(3));

    await act(async () => {
      requests[2].resolve(forecastFor('Kanpur'));
    });
    await screen.findByRole('heading', { name: 'Kanpur outlook' });
    await act(async () => {
      requests[1].resolve(forecastFor('Lucknow'));
    });

    expect(await screen.findByRole('heading', { name: 'Kanpur outlook' })).toBeTruthy();
    expect(requests[1].signal.aborted).toBe(true);
  });
});
