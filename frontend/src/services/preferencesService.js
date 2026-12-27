import api from './api';

export async function getUserPreferences() {
  const { data } = await api.get('/api/users/me/preferences');
  return data;
}

export async function updateUserPreferences(payload) {
  const { data } = await api.put('/api/users/me/preferences', payload);
  return data;
}
