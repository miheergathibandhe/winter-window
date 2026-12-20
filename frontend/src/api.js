const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/$/, '');

async function requestJson(path, { params = {}, method = 'GET', body, signal } = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      qs.set(key, String(value));
    }
  });
  const queryString = qs.toString();
  const url = `${API_BASE}${path}${queryString ? `?${queryString}` : ''}`;

  const response = await fetch(url, {
    method,
    headers: {
      Accept: 'application/json',
      ...(body ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
    signal,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const err = new Error(data.error || `Request failed (${response.status})`);
    err.status = response.status;
    err.detail = data.detail || '';
    throw err;
  }
  return data;
}

export function fetchCities(query = '', { signal } = {}) {
  return requestJson('/cities', { params: { q: query }, signal });
}

export function fetchForecast({
  city,
  destCity,
  travelHours,
  lat,
  lon,
  name,
  admin1,
  demoMissing = false,
  demoDivergence = false,
  forceRefresh = false,
  signal,
}) {
  const demoFlags = [];
  if (demoMissing) demoFlags.push('missing');
  if (demoDivergence) demoFlags.push('divergence');

  return requestJson('/forecast', {
    params: {
      city,
      destCity,
      travelHours,
      lat,
      lon,
      name,
      admin1,
      demo: demoFlags.length ? demoFlags.join(',') : undefined,
      refresh: forceRefresh ? '1' : undefined,
    },
    signal,
  });
}

export function fetchBoard(forceRefresh = false) {
  return requestJson('/board', {
    params: { refresh: forceRefresh ? '1' : undefined },
  });
}

export function fetchHealth() {
  return requestJson('/health');
}

export function subscribeAlert({ email, city, threshold = 60 }) {
  return requestJson('/alerts/subscribe', {
    method: 'POST',
    body: { email, city, threshold },
  });
}

export function triggerTestAlert(city) {
  return requestJson('/alerts/test', {
    method: 'POST',
    body: { city },
  });
}
