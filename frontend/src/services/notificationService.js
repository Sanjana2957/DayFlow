import api from './api';

export const NOTIFICATIONS_UPDATED_EVENT = 'planner:notifications-updated';
export const TASK_ACTIVITY_EVENT = 'planner:task-activity';

function notifyNotificationChange() {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(NOTIFICATIONS_UPDATED_EVENT));
  }
}

export function announceTaskActivity(activity) {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent(TASK_ACTIVITY_EVENT, { detail: activity }));
  notifyNotificationChange();
}

export function getNotificationPath(notification) {
  const route = notification?.metadata?.route;
  const allowedRoots = ['/tasks', '/goals', '/study-planner', '/calendar', '/ai-planner', '/dashboard'];
  if (
    typeof route === 'string'
    && route.startsWith('/')
    && !route.startsWith('//')
    && !route.includes('\\')
    && !/[\u0000-\u001f]/.test(route)
    && allowedRoots.some((root) => route === root || route.startsWith(`${root}?`))
  ) {
    return route;
  }
  return '/notifications';
}

export async function listNotifications(unreadOnly = false) {
  const { data } = await api.get('/api/notifications', { params: { unread_only: unreadOnly } });
  return data;
}

export async function markNotificationRead(id) {
  const { data } = await api.patch(`/api/notifications/${id}/read`);
  notifyNotificationChange();
  return data;
}

export async function markAllNotificationsRead() {
  const { data } = await api.post('/api/notifications/read-all');
  notifyNotificationChange();
  return data;
}

export async function deleteNotification(id) {
  await api.delete(`/api/notifications/${id}`);
  notifyNotificationChange();
}

export async function generateReminders() {
  const { data } = await api.post('/api/notifications/generate-reminders');
  notifyNotificationChange();
  return data;
}

export async function generateRecommendationNotifications() {
  const { data } = await api.post('/api/notifications/generate-recommendations');
  notifyNotificationChange();
  return data;
}
