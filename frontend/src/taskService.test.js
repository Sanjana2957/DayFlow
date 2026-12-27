import { beforeEach, describe, expect, it, vi } from 'vitest';

const { api, announceTaskActivity } = vi.hoisted(() => ({
  api: {
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
  announceTaskActivity: vi.fn(),
}));

vi.mock('./services/api', () => ({ default: api }));
vi.mock('./services/notificationService', () => ({ announceTaskActivity }));

import {
  completeTask,
  createTask,
  deleteTask,
  postponeTask,
  updateTask,
} from './services/taskService';

describe('task mutation notifications', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('announces create, update, completion, reschedule, and delete only after successful API calls', async () => {
    api.post.mockResolvedValueOnce({ data: { id: 't1', title: 'Prepare presentation' } });
    await createTask({ title: 'Prepare presentation' });
    expect(announceTaskActivity).toHaveBeenLastCalledWith(expect.objectContaining({
      kind: 'created',
      title: 'Task created successfully',
      message: 'Prepare presentation',
    }));

    api.patch.mockResolvedValueOnce({ data: { id: 't1', title: 'Updated presentation' } });
    await updateTask('t1', { title: 'Updated presentation' });
    expect(announceTaskActivity).toHaveBeenLastCalledWith(expect.objectContaining({
      kind: 'updated',
      title: 'Task updated',
    }));

    api.patch.mockResolvedValueOnce({ data: { id: 't1', title: 'Updated presentation' } });
    await completeTask('t1');
    expect(announceTaskActivity).toHaveBeenLastCalledWith(expect.objectContaining({
      kind: 'completed',
      title: 'Task completed',
    }));

    api.patch.mockResolvedValueOnce({
      data: { id: 't1', title: 'Updated presentation', deadline: '2027-01-02T15:00:00Z' },
    });
    await postponeTask('t1', { new_deadline: '2027-01-02T15:00:00Z' });
    expect(announceTaskActivity).toHaveBeenLastCalledWith(expect.objectContaining({
      kind: 'rescheduled',
      title: 'Task rescheduled',
      message: expect.stringContaining('Updated presentation'),
    }));

    api.delete.mockResolvedValueOnce({});
    await deleteTask('t1', 'Updated presentation');
    expect(announceTaskActivity).toHaveBeenLastCalledWith(expect.objectContaining({
      kind: 'deleted',
      title: 'Task deleted',
      message: 'Updated presentation',
    }));
  });

  it('does not announce success when the task API operation fails', async () => {
    api.post.mockRejectedValueOnce(new Error('request failed'));
    await expect(createTask({ title: 'Uncreated task' })).rejects.toThrow('request failed');
    expect(announceTaskActivity).not.toHaveBeenCalled();
  });
});
