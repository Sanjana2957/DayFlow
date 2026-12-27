import api from './api';

export async function generateSchedule(payload) {
  const { data } = await api.post('/api/planner/generate', payload);
  return data;
}

export async function approveSchedule(schedule) {
  const { data } = await api.post('/api/planner/approve', schedule);
  return data;
}

export async function validateSchedule(payload) {
  const { data } = await api.post('/api/planner/validate', payload);
  return data;
}

export async function getDailySchedule(date, version = null) {
  const params = { date };
  if (version) params.version = version;
  const { data } = await api.get('/api/planner/daily', { params });
  return data;
}

export async function getWeeklySchedule(startDate) {
  const { data } = await api.get('/api/planner/weekly', {
    params: { start_date: startDate },
  });
  return data;
}

export async function getScheduleHistory(date) {
  const { data } = await api.get('/api/planner/history', { params: { date } });
  return data;
}
