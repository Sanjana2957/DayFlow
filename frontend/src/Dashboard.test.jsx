import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Dashboard from './pages/Dashboard';

vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({ user: { full_name: 'Jamie Rivera', persona: 'student' } }),
}));

vi.mock('./services/taskService', () => ({
  completeTask: vi.fn(),
  createTask: vi.fn(),
  getTaskStats: vi.fn(),
  listTasks: vi.fn(),
  updateTask: vi.fn(),
}));

vi.mock('./services/goalService', () => ({
  listGoals: vi.fn(),
}));

vi.mock('./services/categoryService', () => ({
  getCategoryStats: vi.fn(),
}));

vi.mock('./services/notificationService', () => ({
  listNotifications: vi.fn(),
}));

vi.mock('./services/analyticsService', () => ({
  getProductivityAnalytics: vi.fn(),
}));

vi.mock('./services/studyService', () => ({
  getStudyAnalytics: vi.fn(),
}));

import {
  completeTask,
  createTask,
  getTaskStats,
  listTasks,
  updateTask,
} from './services/taskService';
import { listGoals } from './services/goalService';
import { getCategoryStats } from './services/categoryService';
import { listNotifications } from './services/notificationService';
import { getProductivityAnalytics } from './services/analyticsService';
import { getStudyAnalytics } from './services/studyService';

describe('Dashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getTaskStats.mockResolvedValue({
      total: 3,
      completed: 1,
      pending: 1,
      in_progress: 1,
      postponed: 0,
      overdue: 0,
      completion_rate: 33.3,
    });
    createTask.mockResolvedValue({ id: 'task-new', title: 'Quick task' });
    updateTask.mockResolvedValue({ id: 'task-1', title: 'Updated presentation' });
    completeTask.mockResolvedValue({ id: 'task-1', title: 'Prepare presentation', status: 'Completed' });
    listTasks.mockResolvedValue([
      {
        id: 'task-1',
        title: 'Prepare presentation',
        status: 'In Progress',
        priority: 'High',
        deadline: '2027-01-05T12:00:00Z',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
      {
        id: 'task-2',
        title: 'Submit report',
        status: 'Completed',
        priority: 'Medium',
        completed_at: new Date().toISOString(),
        created_at: new Date().toISOString(),
      },
    ]);
    listGoals.mockResolvedValue([{ id: 'goal-1', title: 'Build portfolio', progress_percentage: 40 }]);
    getCategoryStats.mockResolvedValue({
      items: [{ category: 'Professional', total: 2, completed: 1 }],
    });
    listNotifications.mockResolvedValue({
      unread_count: 1,
      items: [{
        id: 'notification-1',
        title: 'Deadline approaching',
        message: 'Your report is due soon.',
        created_at: new Date().toISOString(),
        is_read: false,
      }],
    });
    getProductivityAnalytics.mockResolvedValue({
      schedule: { adherence: 75, scheduled_items: 4 },
    });
    getStudyAnalytics.mockResolvedValue({
      subject_progress: [{ name: 'Physics', progress: 40 }],
      syllabus_completion_percentage: 40,
      topics_remaining: 3,
      upcoming_examinations: [{ title: 'Physics exam', exam_date: '2027-01-20' }],
    });
  });

  it('uses real task summaries, renders recent activity, and changes the chart range', async () => {
    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>
    );

    expect(await screen.findByText(/Jamie/)).toBeInTheDocument();
    expect(screen.getByText('Active tasks')).toBeInTheDocument();
    expect(screen.getByText('Completed tasks')).toBeInTheDocument();
    expect(screen.getByText('Upcoming deadlines')).toBeInTheDocument();
    expect(await screen.findByText('Deadline approaching')).toBeInTheDocument();
    expect(screen.getAllByText('Prepare presentation').length).toBeGreaterThan(0);
    expect(await screen.findByText(/75% schedule adherence/)).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'Study Planner' })).toBeInTheDocument();
    expect(screen.getByText('Physics exam')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '30 days' }));
    await waitFor(() => expect(getProductivityAnalytics).toHaveBeenCalledTimes(2));
    expect(screen.getByRole('button', { name: '30 days' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('creates, edits, and completes tasks from the dashboard', async () => {
    render(
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>
    );

    await screen.findByText('Your active tasks');
    fireEvent.click(screen.getByRole('button', { name: 'Add task' }));
    fireEvent.change(screen.getByLabelText('Task title'), { target: { value: 'Quick task' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create task' }));
    await waitFor(() => expect(createTask).toHaveBeenCalledWith(expect.objectContaining({
      title: 'Quick task',
      status: 'Pending',
    })));

    fireEvent.click(screen.getByRole('button', { name: 'Edit Prepare presentation' }));
    fireEvent.change(screen.getByLabelText('Task title'), { target: { value: 'Updated presentation' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
    await waitFor(() => expect(updateTask).toHaveBeenCalledWith(
      'task-1',
      expect.objectContaining({ title: 'Updated presentation' }),
      expect.objectContaining({ title: 'Prepare presentation' })
    ));

    fireEvent.click(screen.getByRole('button', { name: 'Complete Prepare presentation' }));
    await waitFor(() => expect(completeTask).toHaveBeenCalledWith('task-1'));
  });
});
