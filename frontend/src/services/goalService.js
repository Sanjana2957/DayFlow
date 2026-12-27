import api from './api';

export async function listGoals() {
  const { data } = await api.get('/api/goals');
  return data;
}

export async function createGoal(payload) {
  const { data } = await api.post('/api/goals', payload);
  return data;
}

export async function updateGoal(goalId, payload) {
  const { data } = await api.put(`/api/goals/${goalId}`, payload);
  return data;
}

export async function deleteGoal(goalId) {
  await api.delete(`/api/goals/${goalId}`);
}

export async function listMilestones(goalId) {
  const params = goalId ? { goal_id: goalId } : {};
  const { data } = await api.get('/api/goals/milestones', { params });
  return data;
}

export async function createMilestone(payload) {
  const { data } = await api.post('/api/goals/milestones', payload);
  return data;
}

export async function updateMilestone(milestoneId, payload) {
  const { data } = await api.put(`/api/goals/milestones/${milestoneId}`, payload);
  return data;
}

export async function deleteMilestone(milestoneId) {
  await api.delete(`/api/goals/milestones/${milestoneId}`);
}
