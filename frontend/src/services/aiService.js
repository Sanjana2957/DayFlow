import api from './api';

export async function getAIStatus() {
  const { data } = await api.get('/api/ai/status');
  return data;
}

export async function sendAIChat(payload) {
  const { data } = await api.post('/api/ai/chat', payload);
  return data;
}

export async function parseAICommand(payload) {
  const { data } = await api.post('/api/ai/parse-command', payload);
  return data;
}

export async function fetchAIRecommendations() {
  const { data } = await api.post('/api/ai/recommendations');
  return data;
}
