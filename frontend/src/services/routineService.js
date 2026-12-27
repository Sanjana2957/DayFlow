import api from './api';

export async function listRoutines() {
  const { data } = await api.get('/api/routines');
  return data;
}

export async function createRoutine(payload) {
  const { data } = await api.post('/api/routines', payload);
  return data;
}

export async function updateRoutine(routineId, payload) {
  const { data } = await api.put(`/api/routines/${routineId}`, payload);
  return data;
}

export async function deleteRoutine(routineId) {
  await api.delete(`/api/routines/${routineId}`);
}

export async function listHabitRecords(routineId) {
  const params = routineId ? { routine_id: routineId } : {};
  const { data } = await api.get('/api/routines/habits', { params });
  return data;
}

export async function setHabitRecord(routineId, payload) {
  const { data } = await api.put(`/api/routines/habits/${routineId}`, {
    routine_id: routineId,
    ...payload,
  });
  return data;
}
