// @vitest-environment jsdom

import { afterEach, describe, expect, it, vi } from 'vitest';
import { fetchForecast } from './api';

describe('API request cancellation', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('passes the supplied signal to fetch', async () => {
    const controller = new AbortController();
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({}),
    });
    vi.stubGlobal('fetch', fetchMock);

    await fetchForecast({ city: 'Delhi', signal: controller.signal });

    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/forecast?city=Delhi'),
      expect.objectContaining({ signal: controller.signal })
    );
  });
});
