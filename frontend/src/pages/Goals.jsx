import React, { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Clock,
  Edit2,
  Loader2,
  Plus,
  Repeat,
  Target,
  Trash2,
} from 'lucide-react';
import AlertBanner from '../components/common/AlertBanner';
import { StatusBadge } from '../components/common/Badges';
import EmptyState from '../components/common/EmptyState';
import LoadingSpinner from '../components/common/LoadingSpinner';
import Modal from '../components/common/Modal';
import { extractApiError } from '../services/api';
import { listCategories } from '../services/categoryService';
import { createGoal, deleteGoal, listGoals, updateGoal } from '../services/goalService';
import * as goalApi from '../services/goalService';
import {
  createRoutine,
  deleteRoutine,
  listRoutines,
  updateRoutine,
} from '../services/routineService';
import * as routineApi from '../services/routineService';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const todayIso = () => new Date().toISOString().slice(0, 10);

const EMPTY_GOAL = {
  title: '',
  description: '',
  category: 'Personal',
  start_date: todayIso(),
  target_date: todayIso(),
  progress_percentage: 0,
  status: 'Active',
};

const EMPTY_ROUTINE = {
  name: '',
  start_time: '07:00',
  end_time: '08:00',
  recurrence_days: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri'],
  category: 'Health',
  is_active: true,
};

export default function Goals() {
  const [activeTab, setActiveTab] = useState('goals');
  const [goals, setGoals] = useState([]);
  const [routines, setRoutines] = useState([]);
  const [categories, setCategories] = useState([]);
  const [milestones, setMilestones] = useState([]);
  const [habitRecords, setHabitRecords] = useState([]);
  const [milestoneForm, setMilestoneForm] = useState({ goal_id: '', title: '', description: '', target_date: todayIso(), progress_percentage: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  // Goal Modal
  const [goalModalOpen, setGoalModalOpen] = useState(false);
  const [editingGoal, setEditingGoal] = useState(null);
  const [goalForm, setGoalForm] = useState(EMPTY_GOAL);
  const [goalError, setGoalError] = useState('');
  const [goalSaving, setGoalSaving] = useState(false);

  // Routine Modal
  const [routineModalOpen, setRoutineModalOpen] = useState(false);
  const [editingRoutine, setEditingRoutine] = useState(null);
  const [routineForm, setRoutineForm] = useState(EMPTY_ROUTINE);
  const [routineError, setRoutineError] = useState('');
  const [routineSaving, setRoutineSaving] = useState(false);

  const loadAll = useCallback(async () => {
    setError('');
    try {
      const [gData, rData, cData] = await Promise.all([
        listGoals(),
        listRoutines(),
        listCategories(),
      ]);
      setGoals(gData);
      setRoutines(rData);
      setCategories(cData);
      try {
        if (typeof goalApi.listMilestones === 'function') {
          setMilestones(await goalApi.listMilestones());
        }
      } catch {
        // Optional Phase 8 enrichment; base goals remain usable if unavailable.
      }
      try {
        if (typeof routineApi.listHabitRecords === 'function') {
          setHabitRecords(await routineApi.listHabitRecords());
        }
      } catch {
        // Optional habit history does not affect existing routine loading.
      }
    } catch (err) {
      setError(extractApiError(err, 'Failed to load goals and routines.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const openGoalCreate = () => {
    setEditingGoal(null);
    setGoalForm({
      ...EMPTY_GOAL,
      start_date: todayIso(),
      target_date: todayIso(),
      category: categories[0]?.name || 'Personal',
    });
    setGoalError('');
    setGoalModalOpen(true);
  };

  const openGoalEdit = (goal) => {
    setEditingGoal(goal);
    setGoalForm({
      title: goal.title,
      description: goal.description || '',
      category: goal.category,
      start_date: goal.start_date,
      target_date: goal.target_date,
      progress_percentage: goal.progress_percentage,
      status: goal.status,
    });
    setGoalError('');
    setGoalModalOpen(true);
  };

  const handleSaveGoal = async (e) => {
    e.preventDefault();
    setGoalError('');
    if (goalForm.target_date < goalForm.start_date) {
      setGoalError('Target date must be on or after the start date.');
      return;
    }
    setGoalSaving(true);
    try {
      const payload = {
        ...goalForm,
        title: goalForm.title.trim(),
        description: goalForm.description.trim(),
        progress_percentage: Number(goalForm.progress_percentage),
      };
      if (editingGoal) {
        await updateGoal(editingGoal.id, payload);
        setFeedback('Goal updated.');
      } else {
        await createGoal(payload);
        setFeedback('Goal created.');
      }
      setGoalModalOpen(false);
      await loadAll();
    } catch (err) {
      setGoalError(extractApiError(err, 'Failed to save goal.'));
    } finally {
      setGoalSaving(false);
    }
  };

  const handleCompleteGoal = async (goal) => {
    try {
      await updateGoal(goal.id, { progress_percentage: 100, status: 'Completed' });
      setFeedback(`Marked "${goal.title}" completed.`);
      await loadAll();
    } catch (err) {
      setError(extractApiError(err, 'Failed to complete goal.'));
    }
  };

  const handleDeleteGoal = async (goal) => {
    try {
      await deleteGoal(goal.id);
      setFeedback(`Deleted goal "${goal.title}".`);
      await loadAll();
    } catch (err) {
      setError(extractApiError(err, 'Failed to delete goal.'));
    }
  };

  const openRoutineCreate = () => {
    setEditingRoutine(null);
    setRoutineForm({
      ...EMPTY_ROUTINE,
      category: categories[0]?.name || 'Health',
    });
    setRoutineError('');
    setRoutineModalOpen(true);
  };

  const openRoutineEdit = (routine) => {
    setEditingRoutine(routine);
    setRoutineForm({
      name: routine.name,
      start_time: routine.start_time,
      end_time: routine.end_time,
      recurrence_days: [...routine.recurrence_days],
      category: routine.category,
      is_active: Boolean(routine.is_active),
    });
    setRoutineError('');
    setRoutineModalOpen(true);
  };

  const toggleDay = (day) => {
    setRoutineForm((prev) => {
      const exists = prev.recurrence_days.includes(day);
      const next = exists
        ? prev.recurrence_days.filter((d) => d !== day)
        : [...prev.recurrence_days, day];
      return { ...prev, recurrence_days: next };
    });
  };

  const handleSaveRoutine = async (e) => {
    e.preventDefault();
    setRoutineError('');
    if (routineForm.end_time <= routineForm.start_time) {
      setRoutineError('End time must be later than start time.');
      return;
    }
    if (routineForm.recurrence_days.length === 0) {
      setRoutineError('Select at least one recurrence day.');
      return;
    }

    setRoutineSaving(true);
    try {
      const payload = { ...routineForm, name: routineForm.name.trim() };
      if (editingRoutine) {
        await updateRoutine(editingRoutine.id, payload);
        setFeedback('Routine updated.');
      } else {
        await createRoutine(payload);
        setFeedback('Routine created.');
      }
      setRoutineModalOpen(false);
      await loadAll();
    } catch (err) {
      setRoutineError(extractApiError(err, 'Failed to save routine.'));
    } finally {
      setRoutineSaving(false);
    }
  };

  const handleToggleRoutineActive = async (routine) => {
    try {
      await updateRoutine(routine.id, { is_active: !routine.is_active });
      await loadAll();
    } catch (err) {
      setError(extractApiError(err, 'Failed to update routine status.'));
    }
  };

  const handleDeleteRoutine = async (routine) => {
    try {
      await deleteRoutine(routine.id);
      setFeedback(`Deleted routine "${routine.name}".`);
      await loadAll();
    } catch (err) {
      setError(extractApiError(err, 'Failed to delete routine.'));
    }
  };

  const handleCreateMilestone = async (event) => {
    event.preventDefault();
    if (!milestoneForm.goal_id) {
      setError('Select a goal for this milestone.');
      return;
    }
    try {
      await goalApi.createMilestone({
        ...milestoneForm,
        progress_percentage: Number(milestoneForm.progress_percentage),
      });
      setMilestoneForm({ goal_id: '', title: '', description: '', target_date: todayIso(), progress_percentage: 0 });
      setFeedback('Milestone created.');
      await loadAll();
    } catch (err) {
      setError(extractApiError(err, 'Failed to create milestone.'));
    }
  };

  const handleHabitCheck = async (routine) => {
    try {
      await routineApi.setHabitRecord(routine.id, {
        record_date: todayIso(),
        completed: true,
        note: '',
      });
      setFeedback(`Checked off "${routine.name}" for today.`);
      await loadAll();
    } catch (err) {
      setError(extractApiError(err, 'Failed to save habit check-in.'));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">Goals & Daily Routines</h2>
          <p className="text-sm text-slate-500">
            Track long-term targets and recurring habits respected by the scheduler in Phase 5.
          </p>
        </div>
        {activeTab !== 'milestones' && (
          <button
            type="button"
            onClick={activeTab === 'goals' ? openGoalCreate : openRoutineCreate}
            className="planner-btn-primary"
          >
            <Plus className="h-4 w-4" />
            {activeTab === 'goals' ? 'New Goal' : 'New Routine'}
          </button>
        )}
      </div>

      {/* Tabs */}
      <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1">
        <button
          type="button"
          onClick={() => setActiveTab('goals')}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors ${
            activeTab === 'goals'
              ? 'bg-brand-50 text-brand-700'
              : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          <Target className="h-4 w-4" />
          Goals ({goals.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('routines')}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors ${
            activeTab === 'routines'
              ? 'bg-brand-50 text-brand-700'
              : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          <Repeat className="h-4 w-4" />
          Daily Routines ({routines.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('milestones')}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors ${
            activeTab === 'milestones'
              ? 'bg-brand-50 text-brand-700'
              : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          <CheckCircle2 className="h-4 w-4" />
          Milestones ({milestones.length})
        </button>
      </div>

      <AlertBanner variant="error" message={error} />
      <AlertBanner variant="success" message={feedback} />

      {loading ? (
        <LoadingSpinner label="Loading goals & routines..." />
      ) : activeTab === 'milestones' ? (
        <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
          <form onSubmit={handleCreateMilestone} className="planner-card h-fit space-y-3">
            <h3 className="font-semibold text-slate-900">Add Milestone</h3>
            <select className="planner-input" value={milestoneForm.goal_id} onChange={(e) => setMilestoneForm({ ...milestoneForm, goal_id: e.target.value })} required>
              <option value="">Select goal</option>
              {goals.map((goal) => <option key={goal.id} value={goal.id}>{goal.title}</option>)}
            </select>
            <input className="planner-input" placeholder="Milestone title" value={milestoneForm.title} onChange={(e) => setMilestoneForm({ ...milestoneForm, title: e.target.value })} required />
            <input className="planner-input" type="date" value={milestoneForm.target_date} onChange={(e) => setMilestoneForm({ ...milestoneForm, target_date: e.target.value })} required />
            <textarea className="planner-input min-h-16" placeholder="Description" value={milestoneForm.description} onChange={(e) => setMilestoneForm({ ...milestoneForm, description: e.target.value })} />
            <button type="submit" className="planner-btn-primary w-full"><Plus className="mr-2 h-4 w-4" />Add milestone</button>
          </form>
          <div className="space-y-3">
            {milestones.length === 0 ? (
              <EmptyState icon={CheckCircle2} title="No milestones" description="Break an active goal into measurable milestones." />
            ) : milestones.map((milestone) => (
              <div key={milestone.id} className="planner-card flex items-center gap-3">
                <div className="flex-1"><p className="font-medium text-slate-900">{milestone.title}</p><p className="text-sm text-slate-500">{milestone.target_date} · {milestone.progress_percentage}% · {milestone.status}</p></div>
                {milestone.status !== 'Completed' && (
                  <button type="button" className="text-emerald-600" onClick={async () => { await goalApi.updateMilestone(milestone.id, { progress_percentage: 100 }); await loadAll(); }} aria-label={`Complete ${milestone.title}`}>
                    <CheckCircle2 className="h-5 w-5" />
                  </button>
                )}
                <button type="button" className="text-slate-400 hover:text-red-600" onClick={async () => { await goalApi.deleteMilestone(milestone.id); await loadAll(); }} aria-label={`Delete ${milestone.title}`}><Trash2 className="h-4 w-4" /></button>
              </div>
            ))}
          </div>
        </div>
      ) : activeTab === 'goals' ? (
        goals.length === 0 ? (
          <EmptyState
            icon={Target}
            title="No goals yet"
            description="Create a goal with a target date to track your progress over time."
            action={
              <button type="button" onClick={openGoalCreate} className="planner-btn-primary">
                <Plus className="h-4 w-4" />
                Create Goal
              </button>
            }
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {goals.map((goal) => (
              <div key={goal.id} className="planner-card-hover p-5 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="text-sm font-semibold text-slate-900">{goal.title}</h3>
                      <StatusBadge status={goal.status} />
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {goal.category} · {goal.start_date} → {goal.target_date}
                    </p>
                  </div>
                  <div className="flex items-center gap-1">
                    {goal.status !== 'Completed' && (
                      <button
                        type="button"
                        onClick={() => handleCompleteGoal(goal)}
                        className="rounded-lg p-1.5 text-emerald-600 hover:bg-emerald-50"
                        aria-label={`Complete ${goal.title}`}
                        title="Mark completed"
                      >
                        <CheckCircle2 className="h-4 w-4" />
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => openGoalEdit(goal)}
                      className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                      aria-label={`Edit ${goal.title}`}
                    >
                      <Edit2 className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteGoal(goal)}
                      className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                      aria-label={`Delete ${goal.title}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                {goal.description && (
                  <p className="text-xs leading-relaxed text-slate-600">{goal.description}</p>
                )}

                <div>
                  <div className="mb-1 flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-600">Progress</span>
                    <span className="font-semibold text-slate-900">{goal.progress_percentage}%</span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-brand-600 transition-all"
                      style={{ width: `${goal.progress_percentage}%` }}
                    />
                  </div>
                </div>
              </div>
            ))}
          </div>
        )
      ) : routines.length === 0 ? (
        <EmptyState
          icon={Repeat}
          title="No daily routines configured"
          description="Add recurring activities like exercise, focused work, or a healthy sleep schedule."
          action={
            <button type="button" onClick={openRoutineCreate} className="planner-btn-primary">
              <Plus className="h-4 w-4" />
              Create Routine
            </button>
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {routines.map((routine) => (
            <div key={routine.id} className="planner-card-hover p-5 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <h3 className="text-sm font-semibold text-slate-900">{routine.name}</h3>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                        routine.is_active
                          ? 'bg-emerald-50 text-emerald-700'
                          : 'bg-slate-100 text-slate-500'
                      }`}
                    >
                      {routine.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </div>
                  <p className="mt-1 flex items-center gap-1.5 text-xs text-slate-500">
                    <Clock className="h-3.5 w-3.5" />
                    {routine.start_time} – {routine.end_time} · {routine.category}
                  </p>
                </div>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => handleHabitCheck(routine)}
                    className="rounded-lg border border-emerald-200 px-2 py-1 text-[11px] font-medium text-emerald-700 hover:bg-emerald-50"
                  >
                    Check today
                  </button>
                  <button
                    type="button"
                    onClick={() => handleToggleRoutineActive(routine)}
                    className="rounded-lg border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                  >
                    {routine.is_active ? 'Pause' : 'Activate'}
                  </button>
                  <button
                    type="button"
                    onClick={() => openRoutineEdit(routine)}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                    aria-label={`Edit ${routine.name}`}
                  >
                    <Edit2 className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteRoutine(routine)}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    aria-label={`Delete ${routine.name}`}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {WEEKDAYS.map((day) => {
                  const selected = routine.recurrence_days.includes(day);
                  return (
                    <span
                      key={day}
                      className={`rounded-md px-2 py-0.5 text-[11px] font-medium ${
                        selected
                          ? 'bg-brand-50 text-brand-700 ring-1 ring-inset ring-brand-200'
                          : 'bg-slate-50 text-slate-400'
                      }`}
                    >
                      {day}
                    </span>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Goal Modal */}
      <Modal
        isOpen={goalModalOpen}
        onClose={() => setGoalModalOpen(false)}
        title={editingGoal ? 'Edit Goal' : 'Create New Goal'}
      >
        <form onSubmit={handleSaveGoal} className="space-y-4">
          <AlertBanner variant="error" message={goalError} />
          <div>
            <label htmlFor="goal-title" className="planner-label">
              Goal title
            </label>
            <input
              id="goal-title"
              type="text"
              value={goalForm.title}
              onChange={(e) => setGoalForm({ ...goalForm, title: e.target.value })}
              className="planner-input"
              required
            />
          </div>
          <div>
            <label htmlFor="goal-desc" className="planner-label">
              Description
            </label>
            <textarea
              id="goal-desc"
              rows={2}
              value={goalForm.description}
              onChange={(e) => setGoalForm({ ...goalForm, description: e.target.value })}
              className="planner-input"
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="goal-category" className="planner-label">
                Category
              </label>
              <select
                id="goal-category"
                value={goalForm.category}
                onChange={(e) => setGoalForm({ ...goalForm, category: e.target.value })}
                className="planner-input"
              >
                {categories.map((c) => (
                  <option key={c.id} value={c.name}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="goal-status" className="planner-label">
                Status
              </label>
              <select
                id="goal-status"
                value={goalForm.status}
                onChange={(e) => setGoalForm({ ...goalForm, status: e.target.value })}
                className="planner-input"
              >
                <option value="Active">Active</option>
                <option value="Paused">Paused</option>
                <option value="Completed">Completed</option>
              </select>
            </div>
            <div>
              <label htmlFor="goal-start" className="planner-label">
                Start date
              </label>
              <input
                id="goal-start"
                type="date"
                value={goalForm.start_date}
                onChange={(e) => setGoalForm({ ...goalForm, start_date: e.target.value })}
                className="planner-input"
                required
              />
            </div>
            <div>
              <label htmlFor="goal-target" className="planner-label">
                Target date
              </label>
              <input
                id="goal-target"
                type="date"
                value={goalForm.target_date}
                onChange={(e) => setGoalForm({ ...goalForm, target_date: e.target.value })}
                className="planner-input"
                required
              />
            </div>
          </div>
          <div>
            <label htmlFor="goal-progress" className="planner-label">
              Progress ({goalForm.progress_percentage}%)
            </label>
            <input
              id="goal-progress"
              type="range"
              min="0"
              max="100"
              step="5"
              value={goalForm.progress_percentage}
              onChange={(e) => setGoalForm({ ...goalForm, progress_percentage: e.target.value })}
              className="w-full accent-brand-600"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setGoalModalOpen(false)} className="planner-btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={goalSaving} className="planner-btn-primary">
              {goalSaving && <Loader2 className="h-4 w-4 animate-spin" />}
              {editingGoal ? 'Save Goal' : 'Create Goal'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Routine Modal */}
      <Modal
        isOpen={routineModalOpen}
        onClose={() => setRoutineModalOpen(false)}
        title={editingRoutine ? 'Edit Routine' : 'Create Daily Routine'}
      >
        <form onSubmit={handleSaveRoutine} className="space-y-4">
          <AlertBanner variant="error" message={routineError} />
          <div>
            <label htmlFor="routine-name" className="planner-label">
              Routine name
            </label>
            <input
              id="routine-name"
              type="text"
              value={routineForm.name}
              onChange={(e) => setRoutineForm({ ...routineForm, name: e.target.value })}
              placeholder="e.g., Morning Exercise"
              className="planner-input"
              required
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label htmlFor="routine-start" className="planner-label">
                Start time
              </label>
              <input
                id="routine-start"
                type="time"
                value={routineForm.start_time}
                onChange={(e) => setRoutineForm({ ...routineForm, start_time: e.target.value })}
                className="planner-input"
                required
              />
            </div>
            <div>
              <label htmlFor="routine-end" className="planner-label">
                End time
              </label>
              <input
                id="routine-end"
                type="time"
                value={routineForm.end_time}
                onChange={(e) => setRoutineForm({ ...routineForm, end_time: e.target.value })}
                className="planner-input"
                required
              />
            </div>
            <div>
              <label htmlFor="routine-cat" className="planner-label">
                Category
              </label>
              <select
                id="routine-cat"
                value={routineForm.category}
                onChange={(e) => setRoutineForm({ ...routineForm, category: e.target.value })}
                className="planner-input"
              >
                {categories.map((c) => (
                  <option key={c.id} value={c.name}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <span className="planner-label">Recurrence days</span>
            <div className="flex flex-wrap gap-2">
              {WEEKDAYS.map((day) => {
                const selected = routineForm.recurrence_days.includes(day);
                return (
                  <button
                    key={day}
                    type="button"
                    onClick={() => toggleDay(day)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                      selected
                        ? 'bg-brand-600 text-white'
                        : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                    }`}
                  >
                    {day}
                  </button>
                );
              })}
            </div>
          </div>

          <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={routineForm.is_active}
              onChange={(e) => setRoutineForm({ ...routineForm, is_active: e.target.checked })}
              className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
            />
            <span>Active (show on calendar & include in scheduling)</span>
          </label>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setRoutineModalOpen(false)}
              className="planner-btn-secondary"
            >
              Cancel
            </button>
            <button type="submit" disabled={routineSaving} className="planner-btn-primary">
              {routineSaving && <Loader2 className="h-4 w-4 animate-spin" />}
              {editingRoutine ? 'Save Routine' : 'Create Routine'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
