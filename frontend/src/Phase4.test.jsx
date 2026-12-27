import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import Tasks from './pages/Tasks';
import Goals from './pages/Goals';

vi.mock('./services/taskService', () => ({
  listTasks: vi.fn(),
  createTask: vi.fn(),
  updateTask: vi.fn(),
  deleteTask: vi.fn(),
  completeTask: vi.fn(),
  postponeTask: vi.fn(),
}));

vi.mock('./services/categoryService', () => ({
  listCategories: vi.fn(),
  createCategory: vi.fn(),
  deleteCategory: vi.fn(),
}));

vi.mock('./services/goalService', () => ({
  listGoals: vi.fn(),
  createGoal: vi.fn(),
  updateGoal: vi.fn(),
  deleteGoal: vi.fn(),
}));

vi.mock('./services/routineService', () => ({
  listRoutines: vi.fn(),
  createRoutine: vi.fn(),
  updateRoutine: vi.fn(),
  deleteRoutine: vi.fn(),
}));

import { completeTask, createTask, listTasks } from './services/taskService';
import { listCategories } from './services/categoryService';
import { createGoal, listGoals } from './services/goalService';
import { createRoutine, listRoutines } from './services/routineService';

const CATEGORIES = [
  { id: 'c1', name: 'Academic', color: '#4F46E5', is_default: true },
  { id: 'c2', name: 'Health', color: '#EF4444', is_default: true },
];

describe('Phase 4: Tasks, Goals, and Routines UI', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    listCategories.mockResolvedValue(CATEGORIES);
    listTasks.mockResolvedValue([
      {
        id: 't1',
        title: 'Study Linear Algebra',
        description: 'Eigenvalues chapter',
        category: 'Academic',
        priority: 'High',
        status: 'Pending',
        deadline: '2026-12-30T10:00:00Z',
        estimated_duration_minutes: 90,
        postpone_count: 0,
      },
    ]);
    listGoals.mockResolvedValue([]);
    listRoutines.mockResolvedValue([]);
  });

  it('loads tasks, creates a task, and marks a task complete', async () => {
    const user = userEvent.setup();
    createTask.mockResolvedValueOnce({ id: 't2', title: 'Morning Jog' });
    completeTask.mockResolvedValueOnce({ id: 't1', status: 'Completed' });

    render(
      <MemoryRouter>
        <Tasks />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Study Linear Algebra')).toBeInTheDocument();
    });
    await user.click(screen.getByRole('button', { name: /Done/i }));
    await waitFor(() => {
      expect(completeTask).toHaveBeenCalledWith('t1');
    });

    await user.click(screen.getByRole('button', { name: /Add Task/i }));
    await user.type(screen.getByLabelText(/Title/i), 'Morning Jog');
    await user.click(screen.getByRole('button', { name: /Create Task/i }));

    await waitFor(() => {
      expect(createTask).toHaveBeenCalled();
    });
  });

  it('validates invalid date ranges for goals and invalid time ranges for routines', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <Goals />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/No goals yet/i)).toBeInTheDocument();
    });

    // Goal invalid date range
    await user.click(screen.getByRole('button', { name: /New Goal/i }));
    await user.type(screen.getByLabelText(/Goal title/i), 'Bad Goal');
    await user.clear(screen.getByLabelText(/Start date/i));
    await user.type(screen.getByLabelText(/Start date/i), '2026-12-25');
    await user.clear(screen.getByLabelText(/Target date/i));
    await user.type(screen.getByLabelText(/Target date/i), '2026-12-10');
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /^Create Goal$/i }));
    expect(screen.getByRole('alert')).toHaveTextContent('on or after');
    expect(createGoal).not.toHaveBeenCalled();

    // Switch to Routines tab and test invalid time range
    await user.click(screen.getByRole('button', { name: /Close modal/i }));
    await user.click(screen.getByRole('button', { name: /Daily Routines/i }));
    await user.click(screen.getByRole('button', { name: /New Routine/i }));
    await user.type(screen.getByLabelText(/Routine name/i), 'Bad Routine');
    await user.clear(screen.getByLabelText(/Start time/i));
    await user.type(screen.getByLabelText(/Start time/i), '10:00');
    await user.clear(screen.getByLabelText(/End time/i));
    await user.type(screen.getByLabelText(/End time/i), '08:00');
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /^Create Routine$/i }));
    expect(screen.getByRole('alert')).toHaveTextContent('later than start time');
    expect(createRoutine).not.toHaveBeenCalled();
  });
});
