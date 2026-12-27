import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import AIPlanner from './pages/AIPlanner';

vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({ user: { persona: 'student' } }),
}));

vi.mock('./services/plannerService', () => ({
  generateSchedule: vi.fn(),
  approveSchedule: vi.fn(),
  getDailySchedule: vi.fn(),
  getScheduleHistory: vi.fn(),
}));

vi.mock('./services/aiService', () => ({
  getAIStatus: vi.fn().mockResolvedValue({
    configured: false,
    available: false,
    provider: 'deterministic-fallback',
  }),
  sendAIChat: vi.fn(),
  fetchAIRecommendations: vi.fn(),
}));

import {
  approveSchedule,
  generateSchedule,
  getDailySchedule,
  getScheduleHistory,
} from './services/plannerService';

const MOCK_PREVIEW = {
  schedule_date: '2026-12-24',
  timezone: 'UTC',
  status: 'preview',
  feasible: false,
  total_scheduled_minutes: 90,
  total_break_minutes: 15,
  available_minutes: 180,
  items: [
    {
      item_type: 'appointment',
      title: 'Fixed Meeting',
      start_utc: '2026-12-24T10:00:00Z',
      end_utc: '2026-12-24T11:00:00Z',
      category: 'Professional',
      locked: true,
      explanation: 'Fixed commitment protected from automatic rescheduling.',
    },
    {
      item_type: 'task',
      title: 'Study Algorithms',
      start_utc: '2026-12-24T11:00:00Z',
      end_utc: '2026-12-24T12:30:00Z',
      task_id: 't1',
      category: 'Academic',
      priority: 'Critical',
      locked: false,
      explanation: 'Critical priority (+40)',
    },
  ],
  unscheduled: [
    {
      task_id: 't2',
      title: 'Extra Reading',
      category: 'Leisure',
      priority: 'Low',
      estimated_duration_minutes: 120,
      priority_score: 8,
      reason: 'Exceeds daily available work limit.',
    },
  ],
  conflicts: [
    {
      conflict_type: 'exceeds_deadline',
      severity: 'warning',
      message: "'Study Algorithms' ends after its deadline.",
      item_titles: ['Study Algorithms'],
    },
  ],
  summary: {},
};

describe('Phase 5: Smart Schedule Planner UI', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getDailySchedule.mockResolvedValue(null);
    getScheduleHistory.mockResolvedValue([]);
  });

  it('generates preview, displays conflicts and unscheduled items, regenerates, and approves', async () => {
    const user = userEvent.setup();
    generateSchedule.mockResolvedValue(MOCK_PREVIEW);
    approveSchedule.mockResolvedValue({ ...MOCK_PREVIEW, id: 's1', version: 1, status: 'approved' });

    render(
      <MemoryRouter>
        <AIPlanner />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/No saved schedule for this date/i)).toBeInTheDocument();
    });

    // Generate preview
    await user.click(screen.getAllByRole('button', { name: /Generate Daily Schedule/i })[0]);
    await waitFor(() => {
      expect(screen.getByText(/Preview Mode — Not Saved Yet/i)).toBeInTheDocument();
      expect(screen.getByText('Fixed Meeting')).toBeInTheDocument();
      expect(screen.getByText('Study Algorithms')).toBeInTheDocument();
      expect(screen.getByText(/ends after its deadline/i)).toBeInTheDocument();
      expect(screen.getByText('Extra Reading')).toBeInTheDocument();
    });

    // Regenerate
    await user.click(screen.getByRole('button', { name: /^Regenerate$/i }));
    await waitFor(() => {
      expect(generateSchedule).toHaveBeenCalledTimes(2);
    });

    // Approve
    await user.click(screen.getByRole('button', { name: /Approve Schedule/i }));
    await waitFor(() => {
      expect(approveSchedule).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/approved and saved as Version 1/i)).toBeInTheDocument();
    });
  });
});
