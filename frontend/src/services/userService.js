import api from './api';

export async function getUserProfile() {
  const { data } = await api.get('/api/users/me');
  return data;
}

export async function updateUserProfile(payload) {
  const { data } = await api.put('/api/users/me', payload);
  return data;
}
