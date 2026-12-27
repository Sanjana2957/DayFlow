import React from 'react';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import AppLayout from './components/layout/AppLayout';

vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({
    user: { full_name: 'Test Planner', email: 'planner@example.test' },
    logout: vi.fn(),
  }),
}));

vi.mock('./services/notificationService', () => ({
  getNotificationPath: vi.fn(() => '/tasks'),
  listNotifications: vi.fn(),
  markNotificationRead: vi.fn(),
  NOTIFICATIONS_UPDATED_EVENT: 'planner:notifications-updated',
  TASK_ACTIVITY_EVENT: 'planner:task-activity',
}));

vi.mock('./services/api', () => ({ API_BASE_URL: 'http://localhost:8000' }));

import { listNotifications } from './services/notificationService';

function renderLayout() {
  return render(
    <MemoryRouter initialEntries={['/dashboard']}>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/dashboard" element={<div>Dashboard content</div>} />
        </Route>
      </Routes>
    </MemoryRouter>
  );
}

describe('shared task and reminder toasts', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
    document.documentElement.removeAttribute('data-theme');
    listNotifications.mockResolvedValue({ items: [], unread_count: 0 });
  });

  it('shows successful task activity immediately, supports dismissal, and follows the selected theme', async () => {
    const user = userEvent.setup();
    renderLayout();
    await waitFor(() => expect(listNotifications).toHaveBeenCalled());

    await user.click(screen.getByRole('button', { name: 'Switch to dark theme' }));
    expect(document.querySelector('.app-shell')).toHaveClass('theme-dark');

    act(() => {
      window.dispatchEvent(new CustomEvent('planner:task-activity', {
        detail: {
          kind: 'created',
          title: 'Task created successfully',
          message: 'Prepare presentation',
        },
      }));
    });

    expect(await screen.findByRole('status')).toHaveTextContent('Task created successfully');
    expect(screen.getByRole('status')).toHaveTextContent('Prepare presentation');
    await user.click(screen.getByRole('button', { name: 'Dismiss notification' }));
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('polls for new overdue reminders and refreshes the unread badge without a page reload', async () => {
    vi.useFakeTimers();
    listNotifications
      .mockResolvedValueOnce({ items: [], unread_count: 0 })
      .mockResolvedValue({
        items: [{
          id: 'reminder-1',
          title: 'Overdue task',
          message: '"Submit report" is overdue and unfinished.',
          category: 'tasks',
          is_read: false,
          created_at: new Date().toISOString(),
          metadata: { task_id: 'task-1', route: '/tasks' },
        }],
        unread_count: 1,
      });
    renderLayout();

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    await act(async () => {
      vi.advanceTimersByTime(15000);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(screen.getByRole('status')).toHaveTextContent('Overdue task');
    expect(screen.getByRole('button', { name: 'View notifications' })).toHaveTextContent('1');

    const secondTab = renderLayout();
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(screen.getAllByRole('status')).toHaveLength(1);
    secondTab.unmount();

    await act(async () => {
      vi.advanceTimersByTime(5500);
    });
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    vi.useRealTimers();
  });

  it('does not toast a scheduled reminder until its scheduled time', async () => {
    vi.useFakeTimers();
    const now = Date.now();
    const reminder = {
      id: 'reminder-scheduled',
      title: 'Task deadline approaching',
      message: '"Prepare presentation" is due soon.',
      category: 'tasks',
      is_read: false,
      created_at: new Date(now).toISOString(),
      scheduled_for: new Date(now + 20000).toISOString(),
      metadata: { task_id: 'task-2', route: '/tasks' },
    };
    listNotifications.mockResolvedValue({ items: [reminder], unread_count: 1 });
    renderLayout();

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(screen.queryByRole('status')).not.toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(15000);
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(screen.queryByRole('status')).not.toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(15000);
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(screen.getByRole('status')).toHaveTextContent('Task deadline approaching');
    expect(screen.getByRole('button', { name: 'View notifications' })).toHaveTextContent('1');
  });
});
