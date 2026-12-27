import api from './api';

export async function listCategories() {
  const { data } = await api.get('/api/categories');
  return data;
}

export async function createCategory(payload) {
  const { data } = await api.post('/api/categories', payload);
  return data;
}

export async function deleteCategory(categoryId) {
  await api.delete(`/api/categories/${categoryId}`);
}

export async function getCategoryStats() {
  const { data } = await api.get('/api/categories/stats');
  return data;
}
