import { render, screen, waitFor } from '@testing-library/react';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import StudyPlanner from './pages/StudyPlanner';
import Analytics from './pages/Analytics';

vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({ user: { persona: 'student' } }),
}));

vi.mock('./services/studyService', () => ({
  adaptMissedStudySessions: vi.fn(),
  applyStudySchedule: vi.fn(),
  createExamination: vi.fn(),
  createRevision: vi.fn(),
  createSubject: vi.fn(),
  createTopic: vi.fn(),
  deleteExamination: vi.fn(),
  deleteSubject: vi.fn(),
  deleteTopic: vi.fn(),
  listExaminations: vi.fn().mockResolvedValue([]),
  listRevisions: vi.fn().mockResolvedValue([]),
  listSubjects: vi.fn().mockResolvedValue([]),
  listTopics: vi.fn().mockResolvedValue([]),
  previewStudySchedule: vi.fn(),
  updateRevision: vi.fn(),
  updateTopic: vi.fn(),
  getStudyAnalytics: vi.fn(),
}));

vi.mock('./services/analyticsService', () => ({
  getProductivityAnalytics: vi.fn().mockResolvedValue({
    tasks: { created: 0, completed: 0, overdue: 0, completion_rate: 0, pending: 0, postponed: 0 },
    time: { total_minutes: 0, category_allocation: {} },
    goals: { active: 0, completed: 0 },
    habits: { completed_checkins: 0, consistency: 0 },
    schedule: { adherence: 0, missed_items: 0 },
    study: { completed_sessions: 0, minutes: 0, missed_sessions: 0, syllabus_completion: 0, upcoming_examinations: [] },
    comparison: { completion_rate_change: 0 },
  }),
  createReport: vi.fn(),
  reportCsvUrl: vi.fn().mockReturnValue('/api/analytics/reports/weekly/csv'),
  downloadReportCsv: vi.fn(),
}));

describe('Phase 8 study planning', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('shows the study planner empty state and subject form', async () => {
    render(<StudyPlanner />);
    await waitFor(() => expect(screen.getByText('Add Subject')).toBeInTheDocument());
    expect(screen.getByText('No subjects yet')).toBeInTheDocument();
  });

  it('renders the real-data productivity analytics empty state', async () => {
    render(<Analytics />);
    await waitFor(() => expect(screen.getByText('No productivity data for this period')).toBeInTheDocument());
  });
});
