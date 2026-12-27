import api from './api';
import { announceTaskActivity } from './notificationService';

function announceTaskChange(kind, title, message, task) {
  announceTaskActivity({
    kind,
    title,
    message,
    taskId: task?.id,
  });
}

export async function listTasks(params = {}) {
  const cleanParams = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
  );
  const { data } = await api.get('/api/tasks', { params: cleanParams });
  return data;
}

export async function getTaskStats() {
  const { data } = await api.get('/api/tasks/stats');
  return data;
}

export async function createTask(payload) {
  const { data } = await api.post('/api/tasks', payload);
  announceTaskChange('created', 'Task created successfully', data.title, data);
  return data;
}

export async function updateTask(taskId, payload, previousTask = null) {
  const { data } = await api.patch(`/api/tasks/${taskId}`, payload);
  const completed = String(payload?.status || '').toLowerCase() === 'completed';
  const hasScheduleInput = Boolean(payload && (
    Object.prototype.hasOwnProperty.call(payload, 'deadline')
    || Object.prototype.hasOwnProperty.call(payload, 'start_time')
  ));
  const scheduleChanged = previousTask
    ? new Date(previousTask.deadline || 0).getTime() !== new Date(data.deadline || 0).getTime()
      || new Date(previousTask.start_time || 0).getTime() !== new Date(data.start_time || 0).getTime()
    : hasScheduleInput;
  const rescheduled = hasScheduleInput && scheduleChanged;
  const kind = completed ? 'completed' : (rescheduled ? 'rescheduled' : 'updated');
  const title = completed ? 'Task completed' : (rescheduled ? 'Task rescheduled' : 'Task updated');
  const hasDeadlineInput = Boolean(payload && Object.prototype.hasOwnProperty.call(payload, 'deadline'));
  const message = rescheduled
    ? (data.deadline
      ? `${data.title} · Due ${new Date(data.deadline).toLocaleString()}`
      : `${data.title} · ${hasDeadlineInput ? 'No deadline set' : 'Scheduled time updated'}`)
    : data.title;
  announceTaskChange(kind, title, message, data);
  return data;
}

export async function deleteTask(taskId, taskTitle = 'Task') {
  await api.delete(`/api/tasks/${taskId}`);
  announceTaskChange('deleted', 'Task deleted', taskTitle, { id: taskId });
}

export async function completeTask(taskId) {
  const { data } = await api.patch(`/api/tasks/${taskId}/complete`);
  announceTaskChange('completed', 'Task completed', data.title, data);
  return data;
}

export async function postponeTask(taskId, payload) {
  const { data } = await api.patch(`/api/tasks/${taskId}/postpone`, payload);
  const message = data.deadline
    ? `${data.title} · Due ${new Date(data.deadline).toLocaleString()}`
    : `${data.title} · No deadline set`;
  announceTaskChange('rescheduled', 'Task rescheduled', message, data);
  return data;
}
