import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import AIPlanner from './pages/AIPlanner';

vi.mock('./context/AuthContext', () => ({
  useAuth: () => ({ user: { persona: 'student' } }),
}));

vi.mock('./services/aiService', () => ({
  getAIStatus: vi.fn(),
  sendAIChat: vi.fn(),
  fetchAIRecommendations: vi.fn(),
}));

vi.mock('./services/plannerService', () => ({
  generateSchedule: vi.fn(),
  approveSchedule: vi.fn(),
  getDailySchedule: vi.fn(),
  getScheduleHistory: vi.fn(),
}));

vi.mock('./services/taskService', () => ({
  createTask: vi.fn(),
  updateTask: vi.fn(),
  deleteTask: vi.fn(),
}));

vi.mock('./services/studyService', () => ({
  applyStudySchedule: vi.fn(),
  createSubject: vi.fn(),
  createTopic: vi.fn(),
  createStudySession: vi.fn(),
  listSubjects: vi.fn(),
}));

import {
  fetchAIRecommendations,
  getAIStatus,
  sendAIChat,
} from './services/aiService';
import {
  approveSchedule,
  generateSchedule,
  getDailySchedule,
  getScheduleHistory,
} from './services/plannerService';
import { createTask, deleteTask, updateTask } from './services/taskService';
import { applyStudySchedule, createSubject, createTopic, createStudySession } from './services/studyService';

describe('Phase 6: AI Planner Assistant', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getAIStatus.mockResolvedValue({
      configured: false,
      available: false,
      provider: 'deterministic-fallback',
      model: 'openai/gpt-oss-20b',
      semantic_search_enabled: false,
      fallback_mode: 'deterministic-rule-based',
      message: 'Fallback mode',
    });
    getDailySchedule.mockResolvedValue(null);
    getScheduleHistory.mockResolvedValue([]);
  });

  it('shows clarification, merges a follow-up, and confirms an extracted task', async () => {
    const user = userEvent.setup();
    sendAIChat
      .mockResolvedValueOnce({
        source: 'fallback',
        fallback_used: true,
        response_type: 'clarification',
        reply: 'How many minutes should I estimate?',
        structured_command: {
          intent: 'create_task',
          summary: 'Task needs a duration.',
          proposed_action: 'ask_clarification',
          needs_clarification: true,
          clarification_question: 'How many minutes should I estimate for this task?',
          extracted_tasks: [{
            title: 'Clean desk',
            description: 'Parsed task',
            category: 'Personal',
            priority: 'Medium',
            estimated_duration_minutes: null,
          }],
          target_date: '2026-12-24',
          constraints: [],
          confidence: 0.78,
        },
        schedule_preview: null,
        recommendations: [],
      })
      .mockResolvedValueOnce({
        source: 'fallback',
        fallback_used: true,
        response_type: 'planner_action',
        reply: 'Task candidate is ready.',
        structured_command: {
          intent: 'create_task',
          summary: 'Clean desk',
          proposed_action: 'confirm_task_creation',
          needs_clarification: false,
          clarification_question: null,
          extracted_tasks: [{
            title: 'Clean desk',
            description: 'Parsed task',
            category: 'Personal',
            priority: 'Medium',
            estimated_duration_minutes: 90,
            deadline: '2026-12-24',
          }],
          target_date: '2026-12-24',
          constraints: [],
          confidence: 0.82,
        },
        schedule_preview: null,
        recommendations: [],
      });
    createTask.mockResolvedValue({ id: 'task-1' });

    render(
      <MemoryRouter>
        <AIPlanner />
      </MemoryRouter>
    );

    expect(await screen.findByText('Deterministic fallback · Groq key missing')).toBeInTheDocument();

    const input = await screen.findByLabelText(/Ask AI planner/i);
    await user.type(input, 'Add a task to clean my desk');
    await user.click(screen.getByRole('button', { name: /^Send$/i }));

    await waitFor(() => {
      expect(screen.getByText(/How many minutes should I estimate/i)).toBeInTheDocument();
    });

    await user.type(input, '90 minutes');
    await user.click(screen.getByRole('button', { name: /^Send$/i }));

    await waitFor(() => {
      expect(screen.getAllByText('Clean desk').length).toBeGreaterThan(0);
    });
    await user.click(screen.getByRole('button', { name: /Confirm & Save Task/i }));

    await waitFor(() => {
      expect(createTask).toHaveBeenCalledWith(expect.objectContaining({
        title: 'Clean desk',
        estimated_duration_minutes: 90,
        is_fixed: false,
      }));
    });
  });

  it('loads database-grounded recommendations and never invokes schedule approval from chat', async () => {
    const user = userEvent.setup();
    fetchAIRecommendations.mockResolvedValue({
      source: 'fallback',
      fallback_used: true,
      recommendations: [{
        title: 'Address overdue task',
        reason: 'An overdue lab report is incomplete.',
        category: 'Academic',
        priority: 'Critical',
        action_hint: 'Complete or postpone it.',
        grounded_in: '1 overdue task in database',
      }],
      data_summary: { overdue_tasks: 1 },
    });

    render(
      <MemoryRouter>
        <AIPlanner />
      </MemoryRouter>
    );

    await user.click(await screen.findByRole('button', { name: /Get Recommendations/i }));
    await waitFor(() => {
      expect(screen.getByText('Address overdue task')).toBeInTheDocument();
    });
    expect(approveSchedule).not.toHaveBeenCalled();
    expect(generateSchedule).not.toHaveBeenCalled();
  });

  it('distinguishes configured Groq from unavailable AI status', async () => {
    getAIStatus.mockResolvedValue({
      configured: true,
      available: true,
      provider: 'groq',
      model: 'openai/gpt-oss-20b',
      semantic_search_enabled: false,
      fallback_mode: 'deterministic-rule-based',
      message: 'Groq is configured',
    });

    const { unmount } = render(
      <MemoryRouter>
        <AIPlanner />
      </MemoryRouter>
    );
    expect(await screen.findByText('Groq configured · openai/gpt-oss-20b')).toBeInTheDocument();
    unmount();

    getAIStatus.mockRejectedValueOnce(new Error('status unavailable'));
    render(
      <MemoryRouter>
        <AIPlanner />
      </MemoryRouter>
    );
    expect(await screen.findByText('AI provider status unavailable')).toBeInTheDocument();
  });

  it('renders general answers and sends recent turns for follow-up questions', async () => {
    const user = userEvent.setup();
    sendAIChat
      .mockResolvedValueOnce({
        source: 'groq',
        fallback_used: false,
        response_type: 'conversation',
        reply: '**Photosynthesis** converts light into chemical energy.\n\n- Plants absorb light\n- They produce sugars',
        structured_command: null,
        recommendations: [],
      })
      .mockResolvedValueOnce({
        source: 'groq',
        fallback_used: false,
        response_type: 'conversation',
        reply: 'In simple terms, plants use sunlight to make food.',
        structured_command: null,
        recommendations: [],
      });

    render(
      <MemoryRouter>
        <AIPlanner />
      </MemoryRouter>
    );

    const input = await screen.findByLabelText(/Ask AI planner/i);
    await user.type(input, 'Explain photosynthesis');
    await user.click(screen.getByRole('button', { name: /^Send$/i }));
    expect(await screen.findByText('Photosynthesis', { selector: 'strong' })).toBeInTheDocument();
    expect(screen.queryByText(/Planner action preview/i)).not.toBeInTheDocument();

    await user.type(input, 'Can you make that simpler?');
    await user.click(screen.getByRole('button', { name: /^Send$/i }));
    expect(await screen.findByText(/In simple terms/)).toBeInTheDocument();
    expect(sendAIChat).toHaveBeenNthCalledWith(
      2,
      expect.objectContaining({
        message: 'Can you make that simpler?',
        history: [
          { role: 'user', content: 'Explain photosynthesis' },
          {
            role: 'assistant',
            content: '**Photosynthesis** converts light into chemical energy.\n\n- Plants absorb light\n- They produce sugars',
          },
        ],
      })
    );
  });

  it('rejects outdated AI response schemas instead of showing an action preview', async () => {
    const user = userEvent.setup();
    sendAIChat.mockResolvedValueOnce({
      source: 'groq',
      fallback_used: false,
      reply: 'Review this proposed task.',
      structured_command: {
        intent: 'create_task',
        needs_clarification: false,
        extracted_tasks: [{
          title: 'Unexpected task preview',
          category: 'Personal',
          priority: 'High',
          estimated_duration_minutes: 30,
        }],
      },
      schedule_preview: null,
      recommendations: [],
    });

    render(
      <MemoryRouter>
        <AIPlanner />
      </MemoryRouter>
    );

    const input = await screen.findByLabelText(/Ask AI planner/i);
    await user.type(input, 'What does my dashboard show today?');
    await user.click(screen.getByRole('button', { name: /^Send$/i }));

    expect(await screen.findByText(/AI backend returned an incompatible response format/i))
      .toBeInTheDocument();
    expect(screen.queryByText('Unexpected task preview')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Confirm & Save Task/i })).not.toBeInTheDocument();
    expect(createTask).not.toHaveBeenCalled();
  });

  it('requires explicit confirmation before applying task updates or deletions', async () => {
    const user = userEvent.setup();
    sendAIChat
      .mockResolvedValueOnce({
        source: 'groq',
        fallback_used: false,
        response_type: 'planner_action',
        reply: 'Preview the requested task change.',
        structured_command: {
          intent: 'update_task',
          task_updates: { priority: 'High' },
          needs_clarification: false,
        },
        task_action_preview: {
          action: 'update',
          task_id: '65a000000000000000000001',
          title: 'Physics homework',
          current_values: { priority: 'Medium' },
          proposed_changes: { priority: 'High' },
        },
        recommendations: [],
      })
      .mockResolvedValueOnce({
        source: 'groq',
        fallback_used: false,
        response_type: 'planner_action',
        reply: 'Preview the requested deletion.',
        structured_command: {
          intent: 'delete_task',
          target_task_id: '65a000000000000000000001',
          needs_clarification: false,
        },
        task_action_preview: {
          action: 'delete',
          task_id: '65a000000000000000000001',
          title: 'Physics homework',
          current_values: { title: 'Physics homework' },
          proposed_changes: {},
        },
        recommendations: [],
      });
    updateTask.mockResolvedValue({ id: '65a000000000000000000001' });
    deleteTask.mockResolvedValue(undefined);

    render(
      <MemoryRouter>
        <AIPlanner />
      </MemoryRouter>
    );

    const input = await screen.findByLabelText(/Ask AI planner/i);
    await user.type(input, 'Change my Physics homework priority to high');
    await user.click(screen.getByRole('button', { name: /^Send$/i }));
    const updateButton = await screen.findByRole('button', { name: /Confirm & Update Task/i });
    expect(updateTask).not.toHaveBeenCalled();
    await user.click(updateButton);
    await waitFor(() => {
      expect(updateTask).toHaveBeenCalledWith(
        '65a000000000000000000001',
        { priority: 'High' }
      );
    });

    await user.type(input, 'Delete my Physics homework');
    await user.click(screen.getByRole('button', { name: /^Send$/i }));
    const deleteButton = await screen.findByRole('button', { name: /Confirm & Delete Task/i });
    expect(deleteTask).not.toHaveBeenCalled();
    await user.click(deleteButton);
    await waitFor(() => {
      expect(deleteTask).toHaveBeenCalledWith('65a000000000000000000001', 'Physics homework');
    });
  });

  it('completes an exam revision clarification and renders an approval-only preview', async () => {
    const user = userEvent.setup();
    sendAIChat
      .mockResolvedValueOnce({
        source: 'fallback',
        fallback_used: true,
        response_type: 'clarification',
        reply: 'What subject or exam are you preparing for?',
        structured_command: {
          intent: 'create_study_plan',
          summary: 'Revision plan needs the exam subject.',
          proposed_action: 'ask_clarification',
          needs_clarification: true,
          clarification_question: 'What subject or exam are you preparing for?',
          extracted_tasks: [],
          target_date: '2026-12-25',
          constraints: ['Exam date: 2026-12-25'],
          confidence: 0.78,
        },
        schedule_preview: null,
        recommendations: [],
      })
      .mockResolvedValueOnce({
        source: 'fallback',
        fallback_used: true,
        response_type: 'clarification',
        reply: 'How many hours would you like to dedicate to physics revision each day?',
        structured_command: {
          intent: 'create_study_plan',
          summary: 'Revision plan for physics needs daily study availability.',
          proposed_action: 'ask_clarification',
          needs_clarification: true,
          extracted_tasks: [],
          target_date: '2026-12-25',
          constraints: ['Subject: physics', 'Exam date: 2026-12-25'],
          confidence: 0.82,
        },
        schedule_preview: null,
        recommendations: [],
      })
      .mockResolvedValueOnce({
        source: 'fallback',
        fallback_used: true,
        response_type: 'planner_action',
        reply: 'Prepared a physics revision-plan preview.',
        structured_command: {
          intent: 'create_study_plan',
          summary: 'physics exam revision plan with 2 hours per day.',
          proposed_action: 'preview_schedule',
          needs_clarification: false,
          extracted_tasks: [],
          target_date: '2026-12-25',
          constraints: ['Subject: physics', 'Daily study availability: 120 minutes'],
          confidence: 0.88,
        },
        schedule_preview: null,
        study_preview: {
          preview_token: '',
          subject_name: 'physics',
          editable: true,
          start_date: '2026-12-23',
          end_date: '2026-12-25',
          days: [{
            date: '2026-12-23',
            items: [{
              title: 'physics: Review core concepts',
              start_utc: '2026-12-23T09:00:00Z',
              end_utc: '2026-12-23T09:45:00Z',
            }],
          }],
          summary: { reason: 'No saved syllabus topics were found for physics.' },
        },
        recommendations: [],
      });

    createSubject.mockResolvedValue({ id: 'subject-1', name: 'physics' });
    createTopic.mockResolvedValue({ id: 'topic-1' });
    createStudySession.mockResolvedValue({ id: 'session-1' });

    render(
      <MemoryRouter>
        <AIPlanner />
      </MemoryRouter>
    );

    const input = await screen.findByLabelText(/Ask AI planner/i);
    await user.type(input, 'I have an exam next Friday. Create a revision plan.');
    await user.click(screen.getByRole('button', { name: /^Send$/i }));
    expect(await screen.findByText(/What subject or exam are you preparing for/i)).toBeInTheDocument();

    await user.type(input, 'physics');
    await user.click(screen.getByRole('button', { name: /^Send$/i }));
    expect(await screen.findByText(/How many hours would you like/i)).toBeInTheDocument();

    await user.type(input, '2');
    await user.click(screen.getByRole('button', { name: /^Send$/i }));
    expect(await screen.findByText(/Revision-plan preview: physics/i)).toBeInTheDocument();
    expect(createStudySession).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: /Approve & Save Sessions/i }));
    await waitFor(() => {
      expect(createSubject).toHaveBeenCalled();
      expect(createTopic).toHaveBeenCalled();
      expect(createStudySession).toHaveBeenCalled();
    });
  });
});
