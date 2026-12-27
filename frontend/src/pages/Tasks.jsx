import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  CalendarClock,
  CheckCircle2,
  Clock,
  Edit2,
  Loader2,
  Plus,
  Search,
  Tag,
  Trash2,
} from 'lucide-react';
import AlertBanner from '../components/common/AlertBanner';
import { PriorityBadge, StatusBadge } from '../components/common/Badges';
import EmptyState from '../components/common/EmptyState';
import LoadingSpinner from '../components/common/LoadingSpinner';
import Modal from '../components/common/Modal';
import { extractApiError } from '../services/api';
import { createCategory, listCategories } from '../services/categoryService';
import {
  completeTask,
  createTask,
  deleteTask,
  listTasks,
  postponeTask,
  updateTask,
} from '../services/taskService';

const PRIORITIES = ['Critical', 'High', 'Medium', 'Low'];
const STATUSES = ['Pending', 'In Progress', 'Completed', 'Postponed', 'Overdue'];

function toInputDateTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function formatDisplayDate(iso) {
  if (!iso) return 'No deadline';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

const EMPTY_FORM = {
  title: '',
  description: '',
  category: 'Personal',
  priority: 'Medium',
  status: 'Pending',
  deadline: '',
  start_time: '',
  estimated_duration_minutes: 60,
  is_fixed: false,
};

export default function Tasks() {
  const [searchParams] = useSearchParams();
  const [tasks, setTasks] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  // Filters & sorting
  const [search, setSearch] = useState(() => searchParams.get('search') || '');
  const [filterCategory, setFilterCategory] = useState('');
  const [filterPriority, setFilterPriority] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [sortBy, setSortBy] = useState('created_at');
  const [sortOrder, setSortOrder] = useState('desc');

  // Task Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingTask, setEditingTask] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState('');
  const [saving, setSaving] = useState(false);

  // Postpone Modal
  const [postponeTarget, setPostponeTarget] = useState(null);
  const [postponeDeadline, setPostponeDeadline] = useState('');
  const [postponeReason, setPostponeReason] = useState('');
  const [postponeSaving, setPostponeSaving] = useState(false);
  const [completingTaskId, setCompletingTaskId] = useState('');

  // Delete Confirmation Modal
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleteSaving, setDeleteSaving] = useState(false);

  // Custom Category Modal
  const [catModalOpen, setCatModalOpen] = useState(false);
  const [catName, setCatName] = useState('');
  const [catColor, setCatColor] = useState('#6366F1');
  const [catError, setCatError] = useState('');
  const [catSaving, setCatSaving] = useState(false);

  const loadData = useCallback(async () => {
    setError('');
    try {
      const [taskData, catData] = await Promise.all([
        listTasks({
          search,
          category: filterCategory,
          priority: filterPriority,
          status: filterStatus,
          sort_by: sortBy,
          sort_order: sortOrder,
        }),
        listCategories(),
      ]);
      setTasks(taskData);
      setCategories(catData);
    } catch (err) {
      setError(extractApiError(err, 'Failed to load tasks.'));
    } finally {
      setLoading(false);
    }
  }, [search, filterCategory, filterPriority, filterStatus, sortBy, sortOrder]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    setSearch(searchParams.get('search') || '');
  }, [searchParams]);

  const openCreateModal = () => {
    setEditingTask(null);
    setForm({
      ...EMPTY_FORM,
      category: categories[0]?.name || 'Personal',
    });
    setFormError('');
    setModalOpen(true);
  };

  const openEditModal = (task) => {
    setEditingTask(task);
    setForm({
      title: task.title,
      description: task.description || '',
      category: task.category,
      priority: task.priority,
      status: task.status === 'Overdue' ? 'Pending' : task.status,
      deadline: toInputDateTime(task.deadline),
      start_time: toInputDateTime(task.start_time),
      estimated_duration_minutes: task.estimated_duration_minutes || 60,
      is_fixed: Boolean(task.is_fixed),
    });
    setFormError('');
    setModalOpen(true);
  };

  const handleSaveTask = async (e) => {
    e.preventDefault();
    setFormError('');
    if (!form.title.trim()) {
      setFormError('Task title is required.');
      return;
    }

    const payload = {
      title: form.title.trim(),
      description: form.description.trim(),
      category: form.category,
      priority: form.priority,
      status: form.status,
      estimated_duration_minutes: Number(form.estimated_duration_minutes) || 60,
      is_fixed: form.is_fixed,
      deadline: form.deadline ? new Date(form.deadline).toISOString() : null,
      start_time: form.start_time ? new Date(form.start_time).toISOString() : null,
    };

    if (payload.start_time && payload.deadline && payload.start_time > payload.deadline) {
      setFormError('Start time cannot be later than deadline.');
      return;
    }

    setSaving(true);
    try {
      if (editingTask) {
        await updateTask(editingTask.id, payload, editingTask);
        setFeedback('Task updated.');
      } else {
        await createTask(payload);
        setFeedback('Task created.');
      }
      setModalOpen(false);
      await loadData();
    } catch (err) {
      setFormError(extractApiError(err, 'Failed to save task.'));
    } finally {
      setSaving(false);
    }
  };

  const handleComplete = async (task) => {
    if (completingTaskId) return;
    setCompletingTaskId(task.id);
    setError('');
    try {
      await completeTask(task.id);
      setFeedback(`Marked "${task.title}" completed.`);
      await loadData();
    } catch (err) {
      setError(extractApiError(err, 'Failed to complete task.'));
    } finally {
      setCompletingTaskId('');
    }
  };

  const handlePostponeSubmit = async (e) => {
    e.preventDefault();
    if (!postponeTarget || postponeSaving) return;
    setPostponeSaving(true);
    try {
      await postponeTask(postponeTarget.id, {
        new_deadline: postponeDeadline ? new Date(postponeDeadline).toISOString() : null,
        reason: postponeReason.trim(),
      });
      setFeedback(`Postponed "${postponeTarget.title}".`);
      setPostponeTarget(null);
      setPostponeDeadline('');
      setPostponeReason('');
      await loadData();
    } catch (err) {
      setError(extractApiError(err, 'Failed to postpone task.'));
    } finally {
      setPostponeSaving(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget || deleteSaving) return;
    setDeleteSaving(true);
    try {
      await deleteTask(deleteTarget.id, deleteTarget.title);
      setFeedback(`Deleted "${deleteTarget.title}".`);
      setDeleteTarget(null);
      await loadData();
    } catch (err) {
      setError(extractApiError(err, 'Failed to delete task.'));
    } finally {
      setDeleteSaving(false);
    }
  };

  const handleCreateCategory = async (e) => {
    e.preventDefault();
    setCatError('');
    if (!catName.trim()) {
      setCatError('Category name is required.');
      return;
    }
    if (catSaving) return;
    setCatSaving(true);
    try {
      await createCategory({ name: catName.trim(), color: catColor });
      setCatName('');
      setCatModalOpen(false);
      setFeedback('Custom category added.');
      await loadData();
    } catch (err) {
      setCatError(extractApiError(err, 'Could not create category.'));
    } finally {
      setCatSaving(false);
    }
  };

  const categoryColorMap = Object.fromEntries(
    categories.map((c) => [c.name.toLowerCase(), c.color])
  );

  return (
    <div className="space-y-6">
      {/* Header & Actions */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900">Task Management</h2>
          <p className="text-sm text-slate-500">
            Organize deadlines, priorities, and estimated durations across categories.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => {
              setCatError('');
              setCatModalOpen(true);
            }}
            className="planner-btn-secondary"
          >
            <Tag className="h-4 w-4" />
            New Category
          </button>
          <button type="button" onClick={openCreateModal} className="planner-btn-primary">
            <Plus className="h-4 w-4" />
            Add Task
          </button>
        </div>
      </div>

      <AlertBanner variant="error" message={error} />
      <AlertBanner variant="success" message={feedback} />

      {/* Search, Filter & Sort Toolbar */}
      <div className="planner-card p-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search tasks..."
              className="planner-input pl-9"
              aria-label="Search tasks"
            />
          </div>

          <select
            value={filterCategory}
            onChange={(e) => setFilterCategory(e.target.value)}
            className="planner-input"
            aria-label="Filter by category"
          >
            <option value="">All Categories</option>
            {categories.map((cat) => (
              <option key={cat.id} value={cat.name}>
                {cat.name}
              </option>
            ))}
          </select>

          <select
            value={filterPriority}
            onChange={(e) => setFilterPriority(e.target.value)}
            className="planner-input"
            aria-label="Filter by priority"
          >
            <option value="">All Priorities</option>
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>

          <select
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            className="planner-input"
            aria-label="Filter by status"
          >
            <option value="">All Statuses</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <select
            value={`${sortBy}:${sortOrder}`}
            onChange={(e) => {
              const [field, ord] = e.target.value.split(':');
              setSortBy(field);
              setSortOrder(ord);
            }}
            className="planner-input"
            aria-label="Sort tasks"
          >
            <option value="created_at:desc">Newest First</option>
            <option value="deadline:asc">Deadline (Soonest)</option>
            <option value="priority:desc">Priority (Highest)</option>
            <option value="title:asc">Title (A–Z)</option>
          </select>
        </div>
      </div>

      {/* Task List */}
      {loading ? (
        <LoadingSpinner label="Loading tasks..." />
      ) : tasks.length === 0 ? (
        <EmptyState
          icon={CheckCircle2}
          title="No tasks found"
          description="Create your first task or clear active filters to see existing items."
          action={
            <button type="button" onClick={openCreateModal} className="planner-btn-primary">
              <Plus className="h-4 w-4" />
              Create Task
            </button>
          }
        />
      ) : (
        <div className="space-y-3">
          {tasks.map((task) => {
            const dotColor = categoryColorMap[task.category.toLowerCase()] || '#6366F1';
            const isCompleted = task.status === 'Completed';
            return (
              <article
                key={task.id}
                className="planner-card-hover p-4 sm:p-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 flex-1 space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className="h-2.5 w-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: dotColor }}
                      aria-hidden="true"
                    />
                    <h3
                      className={`text-sm font-semibold ${
                        isCompleted ? 'line-through text-slate-400' : 'text-slate-900'
                      }`}
                    >
                      {task.title}
                    </h3>
                    <PriorityBadge priority={task.priority} />
                    <StatusBadge status={task.status} />
                  </div>

                  {task.description && (
                    <p className="text-xs text-slate-500 line-clamp-2">{task.description}</p>
                  )}

                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
                    <span className="font-medium text-slate-600">{task.category}</span>
                    <span className="inline-flex items-center gap-1">
                      <CalendarClock className="h-3.5 w-3.5" />
                      {formatDisplayDate(task.deadline)}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5" />
                      {task.estimated_duration_minutes} min
                    </span>
                    {task.postpone_count > 0 && (
                      <span className="text-purple-600">
                        Postponed {task.postpone_count}×
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  {!isCompleted && (
                    <>
                      <button
                        type="button"
                        onClick={() => handleComplete(task)}
                        disabled={Boolean(completingTaskId)}
                        className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs font-medium text-emerald-700 hover:bg-emerald-100"
                        title="Mark completed"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {completingTaskId === task.id ? 'Saving...' : 'Done'}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setPostponeTarget(task);
                          setPostponeDeadline(toInputDateTime(task.deadline));
                          setPostponeReason('');
                        }}
                        className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
                        title="Postpone task"
                      >
                        Postpone
                      </button>
                    </>
                  )}
                  <button
                    type="button"
                    onClick={() => openEditModal(task)}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                    aria-label={`Edit ${task.title}`}
                  >
                    <Edit2 className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setDeleteTarget(task)}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    aria-label={`Delete ${task.title}`}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Create / Edit Task Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingTask ? 'Edit Task' : 'Create New Task'}
      >
        <form onSubmit={handleSaveTask} className="space-y-4">
          <AlertBanner variant="error" message={formError} />

          <div>
            <label htmlFor="task-title" className="planner-label">
              Title
            </label>
            <input
              id="task-title"
              type="text"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              className="planner-input"
              placeholder="e.g., Complete calculus problem set"
              required
            />
          </div>

          <div>
            <label htmlFor="task-desc" className="planner-label">
              Description
            </label>
            <textarea
              id="task-desc"
              rows={3}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              className="planner-input"
              placeholder="Optional notes or checklist details"
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="task-category" className="planner-label">
                Category
              </label>
              <select
                id="task-category"
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                className="planner-input"
              >
                {categories.map((cat) => (
                  <option key={cat.id} value={cat.name}>
                    {cat.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="task-priority" className="planner-label">
                Priority
              </label>
              <select
                id="task-priority"
                value={form.priority}
                onChange={(e) => setForm({ ...form, priority: e.target.value })}
                className="planner-input"
              >
                {PRIORITIES.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="task-status" className="planner-label">
                Status
              </label>
              <select
                id="task-status"
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
                className="planner-input"
              >
                {STATUSES.filter((s) => s !== 'Overdue').map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="task-duration" className="planner-label">
                Estimated Duration (min)
              </label>
              <input
                id="task-duration"
                type="number"
                min="5"
                max="1440"
                step="5"
                value={form.estimated_duration_minutes}
                onChange={(e) => setForm({ ...form, estimated_duration_minutes: e.target.value })}
                className="planner-input"
              />
            </div>

            <div>
              <label htmlFor="task-start" className="planner-label">
                Start Time (optional)
              </label>
              <input
                id="task-start"
                type="datetime-local"
                value={form.start_time}
                onChange={(e) => setForm({ ...form, start_time: e.target.value })}
                className="planner-input"
              />
            </div>

            <div>
              <label htmlFor="task-deadline" className="planner-label">
                Deadline (optional)
              </label>
              <input
                id="task-deadline"
                type="datetime-local"
                value={form.deadline}
                onChange={(e) => setForm({ ...form, deadline: e.target.value })}
                className="planner-input"
              />
            </div>
          </div>

          <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={form.is_fixed}
              onChange={(e) => setForm({ ...form, is_fixed: e.target.checked })}
              className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
            />
            <span>Fixed commitment (never overwrite during auto-scheduling)</span>
          </label>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="planner-btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={saving} className="planner-btn-primary">
              {saving && <Loader2 className="h-4 w-4 animate-spin" />}
              {editingTask ? 'Save Changes' : 'Create Task'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Postpone Modal */}
      <Modal
        isOpen={Boolean(postponeTarget)}
        onClose={() => setPostponeTarget(null)}
        title={`Postpone "${postponeTarget?.title || ''}"`}
        maxWidth="max-w-md"
      >
        <form onSubmit={handlePostponeSubmit} className="space-y-4">
          <div>
            <label htmlFor="postpone-deadline" className="planner-label">
              New deadline (optional)
            </label>
            <input
              id="postpone-deadline"
              type="datetime-local"
              value={postponeDeadline}
              onChange={(e) => setPostponeDeadline(e.target.value)}
              className="planner-input"
            />
          </div>
          <div>
            <label htmlFor="postpone-reason" className="planner-label">
              Reason (optional)
            </label>
            <input
              id="postpone-reason"
              type="text"
              value={postponeReason}
              onChange={(e) => setPostponeReason(e.target.value)}
              placeholder="e.g., Prioritizing urgent exam"
              className="planner-input"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setPostponeTarget(null)} className="planner-btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={postponeSaving} className="planner-btn-primary">
              {postponeSaving && <Loader2 className="h-4 w-4 animate-spin" />}
              {postponeSaving ? 'Postponing...' : 'Confirm Postpone'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Delete Confirmation Modal */}
      <Modal
        isOpen={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Delete Task"
        maxWidth="max-w-sm"
      >
        <p className="text-sm text-slate-600">
          Are you sure you want to permanently delete{' '}
          <strong className="text-slate-900">{deleteTarget?.title}</strong>?
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" onClick={() => setDeleteTarget(null)} className="planner-btn-secondary">
            Cancel
          </button>
          <button
            type="button"
            onClick={handleConfirmDelete}
            disabled={deleteSaving}
            className="inline-flex items-center justify-center rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"
          >
            {deleteSaving ? 'Deleting...' : 'Delete'}
          </button>
        </div>
      </Modal>

      {/* Custom Category Modal */}
      <Modal
        isOpen={catModalOpen}
        onClose={() => setCatModalOpen(false)}
        title="Add Custom Category"
        maxWidth="max-w-sm"
      >
        <form onSubmit={handleCreateCategory} className="space-y-4">
          <AlertBanner variant="error" message={catError} />
          <div>
            <label htmlFor="cat-name" className="planner-label">
              Category name
            </label>
            <input
              id="cat-name"
              type="text"
              value={catName}
              onChange={(e) => setCatName(e.target.value)}
              placeholder="e.g., Finance"
              className="planner-input"
              required
            />
          </div>
          <div>
            <label htmlFor="cat-color" className="planner-label">
              Color
            </label>
            <input
              id="cat-color"
              type="color"
              value={catColor}
              onChange={(e) => setCatColor(e.target.value)}
              className="h-10 w-20 rounded border border-slate-200 p-1 cursor-pointer"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCatModalOpen(false)} className="planner-btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={catSaving} className="planner-btn-primary">
              {catSaving && <Loader2 className="h-4 w-4 animate-spin" />}
              {catSaving ? 'Adding...' : 'Add Category'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
