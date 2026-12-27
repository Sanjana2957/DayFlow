import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Settings from './pages/Settings';

const { mockSetUser } = vi.hoisted(() => ({ mockSetUser: vi.fn() }));

vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({ setUser: mockSetUser }),
}));

vi.mock('./services/authService', () => ({
  fetchHealthStatus: vi.fn().mockResolvedValue(null),
}));

vi.mock('./services/userService', () => ({
  getUserProfile: vi.fn().mockResolvedValue({
    full_name: 'Planner User',
    email: 'planner@example.com',
    persona: 'student',
    timezone: 'UTC',
  }),
  updateUserProfile: vi.fn(),
}));

vi.mock('./services/preferencesService', () => ({
  getUserPreferences: vi.fn(),
  updateUserPreferences: vi.fn().mockResolvedValue({}),
}));

import {
  getUserPreferences,
  updateUserPreferences,
} from './services/preferencesService';
import { updateUserProfile } from './services/userService';

describe('Notification preferences', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSetUser.mockReset();
    updateUserProfile.mockResolvedValue({
      full_name: 'Planner User',
      email: 'planner@example.com',
      persona: 'freelancer',
      timezone: 'UTC',
    });
    getUserPreferences.mockResolvedValue({
      timezone: 'UTC',
      wake_up_time: '07:00',
      sleep_time: '23:00',
      daily_work_hours: 8,
      preferred_break_duration_minutes: 15,
      notification_preferences: {
        enabled: true,
        upcoming_task_minutes_before: 15,
        deadline_reminders: true,
        break_reminders: true,
        daily_summary: true,
        weekly_summary: true,
        quiet_hours_start: '22:00',
        quiet_hours_end: '07:00',
        categories: ['tasks'],
      },
    });
  });

  it('saves selected reminder categories with notification preferences', async () => {
    const user = userEvent.setup();
    render(<Settings />);
    await screen.findByText('Reminder categories');

    await user.click(screen.getByLabelText('Examinations'));
    await user.click(screen.getByRole('button', { name: 'Save Preferences' }));

    await waitFor(() => {
      expect(updateUserPreferences).toHaveBeenCalledWith(expect.objectContaining({
        notification_preferences: expect.objectContaining({
          categories: ['tasks', 'exams'],
        }),
      }));
    });

  });

  it('updates profession and hides student reminder categories immediately', async () => {
    const user = userEvent.setup();
    render(<Settings />);
    await screen.findByText('Reminder categories');

    await user.selectOptions(screen.getByLabelText('Profession or persona'), 'freelancer');
    expect(screen.queryByLabelText('Examinations')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Update Profile' }));

    await waitFor(() => {
      expect(updateUserProfile).toHaveBeenCalledWith(expect.objectContaining({
        persona: 'freelancer',
      }));
      expect(mockSetUser).toHaveBeenCalledWith(expect.objectContaining({
        persona: 'freelancer',
      }));
    });
  });
});
