import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import App from './App';
import { AuthProvider } from './context/AuthContext';
import { TOKEN_STORAGE_KEY } from './services/api';

vi.mock('./services/authService', () => ({
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  fetchCurrentUser: vi.fn(),
  fetchHealthStatus: vi.fn(),
}));

vi.mock('./services/taskService', () => ({
  getTaskStats: vi.fn().mockResolvedValue({
    total: 0,
    completed: 0,
    pending: 0,
    in_progress: 0,
    postponed: 0,
    overdue: 0,
    completion_rate: 0,
  }),
  listTasks: vi.fn().mockResolvedValue([]),
  createTask: vi.fn(),
  updateTask: vi.fn(),
  deleteTask: vi.fn(),
  completeTask: vi.fn(),
  postponeTask: vi.fn(),
}));

vi.mock('./services/goalService', () => ({
  listGoals: vi.fn().mockResolvedValue([]),
  createGoal: vi.fn(),
  updateGoal: vi.fn(),
  deleteGoal: vi.fn(),
}));

vi.mock('./services/categoryService', () => ({
  listCategories: vi.fn().mockResolvedValue([]),
  createCategory: vi.fn(),
  deleteCategory: vi.fn(),
  getCategoryStats: vi.fn().mockResolvedValue({ items: [] }),
}));

vi.mock('./services/notificationService', () => ({
  listNotifications: vi.fn().mockResolvedValue({ items: [], unread_count: 0 }),
  markNotificationRead: vi.fn(),
  getNotificationPath: vi.fn((item) => item.metadata?.route || '/notifications'),
  NOTIFICATIONS_UPDATED_EVENT: 'planner:notifications-updated',
  TASK_ACTIVITY_EVENT: 'planner:task-activity',
}));

vi.mock('./services/analyticsService', () => ({
  getProductivityAnalytics: vi.fn().mockResolvedValue({
    schedule: { adherence: 0, scheduled_items: 0 },
  }),
}));

vi.mock('./services/studyService', () => ({
  getStudyAnalytics: vi.fn().mockResolvedValue({
    subject_progress: [],
    syllabus_completion_percentage: 0,
    topics_remaining: 0,
    upcoming_examinations: [],
  }),
}));

import { fetchCurrentUser, loginUser, registerUser } from './services/authService';
import { listTasks } from './services/taskService';

const MOCK_USER = {
  id: '507f1f77bcf86cd799439011',
  full_name: 'Alice Rivera',
  email: 'alice@example.com',
  persona: 'student',
  timezone: 'UTC',
  is_active: true,
  created_at: '2026-12-23T08:00:00Z',
};

function renderApp(initialEntries = ['/']) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>
  );
}

describe('AI Adaptive Daily Life Planner Frontend (Phase 3)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.sessionStorage.clear();
    window.localStorage.clear();
    document.documentElement.removeAttribute('data-theme');
  });

  it('renders the landing hero, auth choices, and development-only background preview', () => {
    renderApp(['/']);
    expect(
      screen.getByRole('heading', { name: /Plan Your Day\.\s*Shape Your Life\./i })
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        'Bring tasks, routines, goals, and schedules together in one adaptive planner built around your priorities.'
      )
    ).toBeInTheDocument();
    expect(
      screen.getByRole('complementary', { name: /Welcome to a more intentional day/i })
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Create Account/i })).toHaveAttribute(
      'href',
      '/register'
    );
    expect(screen.getByRole('link', { name: /Sign In/i })).toHaveAttribute('href', '/login');
    expect(document.querySelector('.auth-bg-layer')).toBeInTheDocument();
    expect(document.querySelector('.auth-glass-panel')).toBeInTheDocument();
    expect(document.querySelector('main > img')).toBeNull();
  });

  it('switches between the existing registration and sign-in forms from the landing choices', async () => {
    const user = userEvent.setup();
    renderApp(['/']);

    await user.click(screen.getAllByRole('link', { name: /Create Account/i })[0]);
    expect(await screen.findByLabelText(/Profession or persona/i)).toBeInTheDocument();

    await user.click(screen.getByRole('link', { name: /^Sign in$/i }));
    expect(await screen.findByText('Welcome back')).toBeInTheDocument();

    await user.click(screen.getByRole('link', { name: /Create one/i }));
    expect(await screen.findByLabelText(/Profession or persona/i)).toBeInTheDocument();
  });

  it('redirects unauthenticated users away from protected dashboard', async () => {
    renderApp(['/dashboard']);
    await waitFor(() => {
      expect(screen.getByText('Welcome back')).toBeInTheDocument();
    });
  });

  it('validates login form and displays API errors cleanly', async () => {
    const user = userEvent.setup();
    renderApp(['/login']);

    await user.click(screen.getByRole('button', { name: /Sign in/i }));
    expect(screen.getByRole('alert')).toHaveTextContent('valid email address');

    loginUser.mockRejectedValueOnce({
      response: {
        status: 401,
        data: { message: 'Invalid email or password.' },
      },
    });

    await user.type(screen.getByLabelText(/Email address/i), 'alice@example.com');
    await user.type(screen.getByLabelText(/^Password$/i), 'WrongPass!1');
    await user.click(screen.getByRole('button', { name: /Sign in/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Invalid email or password.');
    });
  });

  it('logs in successfully, renders dashboard with honest empty states, and logs out', async () => {
    const user = userEvent.setup();
    loginUser.mockResolvedValueOnce({
      access_token: 'mock-jwt-token',
      token_type: 'bearer',
      expires_in: 3600,
      user: MOCK_USER,
    });

    renderApp(['/login']);

    await user.type(screen.getByLabelText(/Email address/i), 'alice@example.com');
    await user.type(screen.getByLabelText(/^Password$/i), 'StrongPass!1');
    await user.click(screen.getByRole('button', { name: /Sign in/i }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Alice/i })).toBeInTheDocument();
      expect(screen.getByText(/Make your next move with AI/i)).toBeInTheDocument();
      expect(screen.getByText(/No tasks yet/i)).toBeInTheDocument();
      expect(screen.getByRole('link', { name: /Open AI Planner/i })).toBeInTheDocument();
      expect(screen.getAllByRole('link', { name: /Study Planner/i }).length).toBeGreaterThan(0);
    });
    await user.click(screen.getByRole('button', { name: /Switch to dark theme/i }));
    expect(document.documentElement).toHaveAttribute('data-theme', 'dark');

    expect(window.sessionStorage.getItem(TOKEN_STORAGE_KEY)).toBe('mock-jwt-token');

    await user.type(screen.getByRole('searchbox', { name: /Search tasks/i }), 'presentation');
    await user.keyboard('{Enter}');
    expect(await screen.findByText('Task Management')).toBeInTheDocument();
    expect(listTasks).toHaveBeenCalledWith(expect.objectContaining({ search: 'presentation' }));

    await user.click(screen.getByRole('button', { name: /Sign out/i }));
    await waitFor(() => {
      expect(screen.getByText('Welcome back')).toBeInTheDocument();
    });
    expect(window.sessionStorage.getItem(TOKEN_STORAGE_KEY)).toBeNull();
  });

  it('validates registration form and registers a new user', async () => {
    const user = userEvent.setup();
    renderApp(['/register']);

    await user.type(screen.getByLabelText(/Full name/i), 'Alice Rivera');
    await user.type(screen.getByLabelText(/Email address/i), 'alice@example.com');
    await user.type(screen.getByLabelText(/^Password$/i), 'weak');
    await user.type(screen.getByLabelText(/^Confirm password$/i), 'weak');
    await user.click(screen.getByRole('button', { name: /Create account/i }));

    expect(screen.getByRole('alert')).toHaveTextContent('at least 8 characters');

    await user.clear(screen.getByLabelText(/^Password$/i));
    await user.clear(screen.getByLabelText(/^Confirm password$/i));
    await user.type(screen.getByLabelText(/^Password$/i), 'StrongPass!1');
    await user.type(screen.getByLabelText(/^Confirm password$/i), 'Mismatch!1');
    await user.click(screen.getByRole('button', { name: /Create account/i }));
    expect(screen.getByRole('alert')).toHaveTextContent('do not match');

    registerUser.mockResolvedValueOnce({
      access_token: 'new-jwt-token',
      token_type: 'bearer',
      expires_in: 3600,
      user: MOCK_USER,
    });

    await user.clear(screen.getByLabelText(/^Confirm password$/i));
    await user.type(screen.getByLabelText(/^Confirm password$/i), 'StrongPass!1');
    await user.click(screen.getByRole('button', { name: /Create account/i }));
    expect(screen.getByRole('alert')).toHaveTextContent('select your profession or persona');
    await user.selectOptions(screen.getByLabelText(/Profession or persona/i), 'student');
    await user.click(screen.getByRole('button', { name: /Create account/i }));

    await waitFor(() => {
      expect(screen.getByText(/No tasks yet/i)).toBeInTheDocument();
    });
    expect(registerUser).toHaveBeenCalledWith(expect.objectContaining({ persona: 'student' }));
  });

  it('hides study navigation and redirects direct study access for non-students', async () => {
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, 'existing-token');
    fetchCurrentUser.mockResolvedValueOnce({ ...MOCK_USER, persona: 'freelancer' });
    renderApp(['/study-planner']);

    await waitFor(() => {
      expect(screen.getByText(/Make your next move with AI/i)).toBeInTheDocument();
    });
    expect(screen.queryByRole('link', { name: /Study Planner/i })).not.toBeInTheDocument();
    expect(screen.queryByText('Study Planner')).not.toBeInTheDocument();
  });

  it('hydrates authenticated session from stored token on reload', async () => {
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, 'existing-jwt-token');
    fetchCurrentUser.mockResolvedValueOnce(MOCK_USER);

    renderApp(['/dashboard']);
    await waitFor(() => {
      expect(screen.getByText(/Recent activity/i)).toBeInTheDocument();
    });
  });
});
