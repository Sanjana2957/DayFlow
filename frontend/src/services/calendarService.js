import api from './api';

export async function fetchCalendarEvents(params = {}) {
  const { data } = await api.get('/api/calendar', { params });
  return data;
}
