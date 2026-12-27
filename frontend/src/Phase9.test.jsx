import { render, screen, waitFor } from '@testing-library/react';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import Notifications from './pages/Notifications';
import Analytics from './pages/Analytics';

const { mockAuthUser } = vi.hoisted(() => ({ mockAuthUser: { persona: 'student' } }));

vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({ user: mockAuthUser }),
}));

vi.mock('./services/notificationService', () => ({
  listNotifications: vi.fn(),
  markNotificationRead: vi.fn(),
  markAllNotificationsRead: vi.fn(),
  deleteNotification: vi.fn(),
  generateReminders: vi.fn(),
  generateRecommendationNotifications: vi.fn(),
  NOTIFICATIONS_UPDATED_EVENT: 'planner:notifications-updated',
  getNotificationPath: vi.fn((item) => item.metadata?.route || '/notifications'),
}));

vi.mock('./services/analyticsService', () => ({
  getProductivityAnalytics: vi.fn(),
  createReport: vi.fn(),
  reportCsvUrl: vi.fn().mockReturnValue('/api/analytics/reports/weekly/csv'),
  downloadReportCsv: vi.fn(),
}));

import {
  deleteNotification,
  generateRecommendationNotifications,
  generateReminders,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from './services/notificationService';
import { getProductivityAnalytics } from './services/analyticsService';

function CurrentRoute() {
  const location = useLocation();
  return <output data-testid="current-route">{`${location.pathname}${location.search}`}</output>;
}

function renderNotifications() {
  return render(
    <MemoryRouter initialEntries={['/notifications']}>
      <Notifications />
      <CurrentRoute />
    </MemoryRouter>,
  );
}

const sampleNotifications = [
  {
    id: 'task-1',
    title: 'Report deadline approaching',
    message: 'Your report is due soon.',
    category: 'tasks',
    priority: 'high',
    is_read: false,
    scheduled_for: '2026-12-26T10:00:00Z',
    created_at: '2026-12-26T09:00:00Z',
    metadata: { route: '/tasks?search=Report' },
  },
  {
    id: 'goal-1',
    title: 'Goal deadline approaching',
    message: 'Your portfolio goal is due tomorrow.',
    category: 'goals',
    priority: 'normal',
    is_read: true,
    scheduled_for: '2026-12-26T08:00:00Z',
    created_at: '2026-12-25T08:00:00Z',
    metadata: { route: '/goals' },
  },
  {
    id: 'study-1',
    title: 'Upcoming examination',
    message: 'Your Physics exam is scheduled soon.',
    category: 'exams',
    priority: 'high',
    is_read: false,
    scheduled_for: '2026-12-26T07:00:00Z',
    created_at: '2026-12-25T07:00:00Z',
    metadata: { route: '/study-planner' },
  },
];

describe('Phase 9 notifications and reports', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockAuthUser.persona = 'student';
    listNotifications.mockResolvedValue({ items: [], unread_count: 0 });
    markNotificationRead.mockResolvedValue({});
    markAllNotificationsRead.mockResolvedValue({ updated: 0 });
    deleteNotification.mockResolvedValue();
    generateReminders.mockResolvedValue({ created: 0 });
    generateRecommendationNotifications.mockResolvedValue({
      created: 0,
      source: 'fallback',
      fallback_used: true,
    });
  });

  it('renders notification empty state', async () => {
    renderNotifications();
    await waitFor(() => expect(screen.getByText('You’re all caught up')).toBeInTheDocument());
    expect(generateReminders).toHaveBeenCalledTimes(1);
  });

  it('hides student notifications and recounts unread items for non-students', async () => {
    mockAuthUser.persona = 'freelancer';
    listNotifications.mockResolvedValue({
      items: sampleNotifications,
      unread_count: 2,
    });

    renderNotifications();
    expect(await screen.findByText('Report deadline approaching')).toBeInTheDocument();
    expect(screen.queryByText('Upcoming examination')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Study' })).not.toBeInTheDocument();
    expect(screen.getByText(/1 unread/)).toBeInTheDocument();
  });

  it('refreshes persisted notifications when the shared store announces an update', async () => {
    listNotifications
      .mockResolvedValueOnce({ items: [], unread_count: 0 })
      .mockResolvedValue({
        items: [sampleNotifications[0]],
        unread_count: 1,
      });
    renderNotifications();
    await screen.findByText('You’re all caught up');

    window.dispatchEvent(new CustomEvent('planner:notifications-updated'));
    await screen.findByRole('heading', { name: 'Report deadline approaching' });
    expect(screen.getByText('1 unread · Based on your planner records and preferences')).toBeInTheDocument();
  });

  it('filters actual notifications by unread, task, and study categories', async () => {
    const user = userEvent.setup();
    listNotifications.mockResolvedValue({
      items: sampleNotifications,
      unread_count: 2,
    });
    renderNotifications();
    await screen.findByRole('heading', { name: 'Report deadline approaching' });

    await user.click(screen.getByRole('button', { name: 'Tasks' }));
    expect(screen.getByRole('heading', { name: 'Report deadline approaching' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Goal deadline approaching' })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Study' }));
    expect(screen.getByRole('heading', { name: 'Upcoming examination' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Unread' }));
    expect(screen.queryByRole('heading', { name: 'Goal deadline approaching' })).not.toBeInTheDocument();
    expect(screen.getByText('2 unread · Based on your planner records and preferences')).toBeInTheDocument();
  });

  it('updates unread state immediately, marks all read, and dismisses without error', async () => {
    const user = userEvent.setup();
    listNotifications.mockResolvedValue({
      items: sampleNotifications,
      unread_count: 2,
    });
    renderNotifications();
    await screen.findByRole('heading', { name: 'Report deadline approaching' });

    await user.click(screen.getByRole('button', { name: 'Mark Report deadline approaching as read' }));
    expect(markNotificationRead).toHaveBeenCalledWith('task-1');
    expect(screen.getByText('1 unread · Based on your planner records and preferences')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Mark all read' }));
    expect(markAllNotificationsRead).toHaveBeenCalledTimes(1);
    expect(screen.getByText('0 unread · Based on your planner records and preferences')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Dismiss Goal deadline approaching' }));
    expect(deleteNotification).toHaveBeenCalledWith('goal-1');
    expect(screen.queryByRole('heading', { name: 'Goal deadline approaching' })).not.toBeInTheDocument();
  });

  it('marks an unread notification read before opening its related planner page', async () => {
    const user = userEvent.setup();
    listNotifications.mockResolvedValue({
      items: [sampleNotifications[0]],
      unread_count: 1,
    });
    renderNotifications();
    await screen.findByRole('heading', { name: 'Report deadline approaching' });

    await user.click(screen.getByRole('button', { name: 'Open Report deadline approaching' }));
    await waitFor(() => expect(screen.getByTestId('current-route')).toHaveTextContent('/tasks?search=Report'));
    expect(markNotificationRead).toHaveBeenCalledWith('task-1');
  });

  it('renders analytics empty state for no real period records', async () => {
    getProductivityAnalytics.mockResolvedValue({
      tasks: { created: 0, completed: 0, overdue: 0, completion_rate: 0, pending: 0, postponed: 0 },
      time: { total_minutes: 0, category_allocation: {} },
      goals: { active: 0, completed: 0 },
      habits: { completed_checkins: 0, consistency: 0 },
      schedule: { adherence: 0, missed_items: 0 },
      study: { completed_sessions: 0, minutes: 0, missed_sessions: 0, syllabus_completion: 0, upcoming_examinations: [] },
      comparison: { completion_rate_change: 0 },
    });
    render(<Analytics />);
    await waitFor(() => expect(screen.getByText('No productivity data for this period')).toBeInTheDocument());
  });

  it('does not render study analytics for non-student profiles', async () => {
    mockAuthUser.persona = 'other';
    getProductivityAnalytics.mockResolvedValue({
      tasks: { created: 1, completed: 0, overdue: 0, completion_rate: 0, pending: 1, postponed: 0 },
      time: { total_minutes: 0, category_allocation: {} },
      goals: { active: 0, completed: 0 },
      habits: { completed_checkins: 0, consistency: 0 },
      schedule: { adherence: 0, missed_items: 0 },
      study: { completed_sessions: 3, minutes: 90, missed_sessions: 1, syllabus_completion: 25, upcoming_examinations: [] },
      comparison: { completion_rate_change: 0 },
    });

    render(<Analytics />);
    expect(await screen.findByText('Tasks created')).toBeInTheDocument();
    expect(screen.queryByText('Study minutes')).not.toBeInTheDocument();
    expect(screen.queryByText('Study integration')).not.toBeInTheDocument();
  });
});
