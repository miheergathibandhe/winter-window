// @vitest-environment jsdom

import { act, fireEvent, render, screen } from '@testing-library/react';
import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fetchCities } from '../api';
import CitySearchInput from './CitySearchInput';

vi.mock('../api', () => ({ fetchCities: vi.fn() }));

function deferred() {
  let resolve;
  const promise = new Promise((resolvePromise) => {
    resolve = resolvePromise;
  });
  return { promise, resolve };
}

function SearchHarness() {
  const [value, setValue] = React.useState('');
  return (
    <CitySearchInput
      id="city"
      label="Search city"
      value={value}
      placeholder="Search"
      onChange={setValue}
      onSelect={() => {}}
    />
  );
}

describe('city suggestion request ordering', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('ignores suggestions from an obsolete search', async () => {
    vi.useFakeTimers();
    const first = deferred();
    const second = deferred();
    const requests = [];
    fetchCities.mockImplementation((query, options) => {
      requests.push({ query, signal: options.signal });
      return query === 'De' ? first.promise : second.promise;
    });

    render(<SearchHarness />);
    const input = screen.getByRole('combobox');
    fireEvent.change(input, { target: { value: 'De' } });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(220);
    });

    fireEvent.change(input, { target: { value: 'Delhi' } });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(220);
    });

    await act(async () => {
      second.resolve({ cities: [{ name: 'Delhi', admin1: 'Delhi', latitude: 28.6, longitude: 77.2 }] });
    });
    expect(screen.getByRole('option', { name: /Delhi/ })).toBeTruthy();

    await act(async () => {
      first.resolve({ cities: [{ name: 'Dehradun', admin1: 'Uttarakhand', latitude: 30.3, longitude: 78.0 }] });
    });

    expect(screen.queryByRole('option', { name: /Dehradun/ })).toBeNull();
    expect(requests[0].signal.aborted).toBe(true);
  });
});
