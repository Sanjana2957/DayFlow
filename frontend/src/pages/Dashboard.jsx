import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  ArrowUpRight,
  Bell,
  BookOpen,
  CalendarClock,
  CheckCircle2,
  Clock3,
  ListTodo,
  Pencil,
  Plus,
  Sparkles,
  Target,
  TrendingUp,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useAuth } from '../context/AuthContext';
import EmptyState from '../components/common/EmptyState';
import AlertBanner from '../components/common/AlertBanner';
import { extractApiError } from '../services/api';
import { getCategoryStats } from '../services/categoryService';
import { listGoals } from '../services/goalService';
import { listNotifications } from '../services/notificationService';
import { getProductivityAnalytics } from '../services/analyticsService';
import { getStudyAnalytics } from '../services/studyService';
import {
  completeTask,
  createTask,
  getTaskStats,
  listTasks,
  updateTask,
} from '../services/taskService';
import { formatGreetingDate, getGreetingPhrase } from '../utils/constants';

const pad = (value) => String(value).padStart(2, '0');
const dateKey = (value) => {
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
};
const toLocalInput = (value) => {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

function makeTrend(tasks, days) {
  const today = new Date();
  const trend = [];
  for (let offset = days - 1; offset >= 0; offset -= 1) {
    const day = new Date(today.getFullYear(), today.getMonth(), today.getDate() - offset);
    const key = dateKey(day);
    trend.push({
      key,
      day: day.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }),
      created: tasks.filter((task) => dateKey(task.created_at) === key).length,
      completed: tasks.filter((task) => dateKey(task.completed_at) === key).length,
    });
  }
  return trend;
}

function MiniBars({ data, color, label }) {
  const max = Math.max(1, ...data);
  return (
    <div className="dashboard-mini-bars" role="img" aria-label={`${label} recent daily trend`}>
      {data.map((value, index) => (
        <span
          key={`${label}-${index}`}
          style={{
            height: value === 0 ? '2px' : `${Math.max(14, (value / max) * 100)}%`,
            background: color,
            opacity: value === 0 ? 0.25 : 0.9,
          }}
          title={`${value} task${value === 1 ? '' : 's'}`}
        />
      ))}
    </div>
  );
}

function formatActivityTime(value) {
  if (!value) return 'Recently';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? 'Recently'
    : date.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

export default function Dashboard() {
  const { user } = useAuth();
  const firstName = user?.full_name?.trim().split(/\s+/)[0] || 'there';
  const [stats, setStats] = useState(null);
  const [tasks, setTasks] = useState([]);
  const [upcomingDeadlines, setUpcomingDeadlines] = useState([]);
  const [activeGoals, setActiveGoals] = useState([]);
  const [categoryStats, setCategoryStats] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [studyAnalytics, setStudyAnalytics] = useState(null);
  const [studyError, setStudyError] = useState('');
  const [range, setRange] = useState(7);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [activityError, setActivityError] = useState('');
  const [taskDialogOpen, setTaskDialogOpen] = useState(false);
  const [editingTask, setEditingTask] = useState(null);
  const [taskTitle, setTaskTitle] = useState('');
  const [taskDeadline, setTaskDeadline] = useState('');
  const [taskDialogError, setTaskDialogError] = useState('');
  const [taskSaving, setTaskSaving] = useState(false);
  const [completingTaskId, setCompletingTaskId] = useState('');

  const refreshTaskData = async () => {
    const [taskStats, allTasks] = await Promise.all([
      getTaskStats(),
      listTasks({ sort_by: 'created_at', sort_order: 'desc' }),
    ]);
    const ownedTasks = allTasks || [];
    setStats(taskStats);
    setTasks(ownedTasks);
    setUpcomingDeadlines(
      ownedTasks
        .filter((task) => task.deadline && task.status !== 'Completed' && new Date(task.deadline).getTime() >= Date.now())
        .sort((a, b) => a.deadline.localeCompare(b.deadline))
    );
  };

  const openCreateTask = () => {
    setEditingTask(null);
    setTaskTitle('');
    setTaskDeadline('');
    setTaskDialogError('');
    setTaskDialogOpen(true);
  };

  const openEditTask = (task) => {
    setEditingTask(task);
    setTaskTitle(task.title);
    setTaskDeadline(toLocalInput(task.deadline));
    setTaskDialogError('');
    setTaskDialogOpen(true);
  };

  const handleTaskSave = async (event) => {
    event.preventDefault();
    const title = taskTitle.trim();
    if (!title) {
      setTaskDialogError('Task title is required.');
      return;
    }
    if (taskSaving) return;
    const deadline = taskDeadline ? new Date(taskDeadline).toISOString() : null;
    setTaskSaving(true);
    setTaskDialogError('');
    try {
      if (editingTask) {
        await updateTask(editingTask.id, { title, deadline }, editingTask);
      } else {
        await createTask({
          title,
          deadline,
          category: 'Personal',
          priority: 'Medium',
          status: 'Pending',
          estimated_duration_minutes: 60,
        });
      }
    } catch (error) {
      setTaskDialogError(extractApiError(error, 'Could not save this task.'));
      setTaskSaving(false);
      return;
    }
    setTaskSaving(false);
    setTaskDialogOpen(false);
    try {
      await refreshTaskData();
    } catch (error) {
      setError(extractApiError(error, 'Task saved, but the dashboard could not refresh.'));
    }
  };

  const handleCompleteTask = async (task) => {
    if (completingTaskId) return;
    setCompletingTaskId(task.id);
    try {
      await completeTask(task.id);
    } catch (error) {
      setError(extractApiError(error, 'Could not complete this task.'));
      setCompletingTaskId('');
      return;
    }
    try {
      await refreshTaskData();
    } catch (error) {
      setError(extractApiError(error, 'Task completed, but the dashboard could not refresh.'));
    } finally {
      setCompletingTaskId('');
    }
  };

  useEffect(() => {
    let active = true;
    Promise.all([
      getTaskStats(),
      listTasks({ sort_by: 'created_at', sort_order: 'desc' }),
      listGoals(),
      getCategoryStats(),
    ])
      .then(([taskStats, allTasks, allGoals, categories]) => {
        if (!active) return;
        const ownedTasks = allTasks || [];
        setStats(taskStats);
        setTasks(ownedTasks);
        setUpcomingDeadlines(
          ownedTasks
            .filter((task) => task.deadline && task.status !== 'Completed' && new Date(task.deadline).getTime() >= Date.now())
            .sort((a, b) => a.deadline.localeCompare(b.deadline))
        );
        setActiveGoals((allGoals || []).filter((goal) => goal.status !== 'Completed').slice(0, 3));
        setCategoryStats((categories?.items || []).filter((item) => item.total > 0));
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, 'Unable to load your planner dashboard.'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    listNotifications(false)
      .then((data) => {
        if (active) setNotifications((data.items || []).slice(0, 8));
      })
      .catch((err) => {
        if (active) setActivityError(extractApiError(err, 'Recent notifications could not be loaded.'));
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    if (user?.persona !== 'student') {
      setStudyAnalytics(null);
      setStudyError('');
      return () => { active = false; };
    }

    getStudyAnalytics()
      .then((result) => {
        if (active) setStudyAnalytics(result);
      })
      .catch((err) => {
        if (active) setStudyError(extractApiError(err, 'Study progress could not be loaded.'));
      });
    return () => { active = false; };
  }, [user?.persona]);

  useEffect(() => {
    let active = true;
    const end = new Date();
    const start = new Date(end.getFullYear(), end.getMonth(), end.getDate() - range + 1);
    getProductivityAnalytics(dateKey(start), dateKey(end), false)
      .then((result) => {
        if (active) setAnalytics(result);
      })
      .catch(() => {
        if (active) setAnalytics(null);
      });
    return () => { active = false; };
  }, [range]);

  const trend = useMemo(() => makeTrend(tasks, range), [tasks, range]);
  const activity = useMemo(() => {
    const taskItems = tasks.slice(0, 8).map((task) => ({
      id: `task-${task.id}`,
      title: task.title,
      detail: task.status === 'Completed' ? 'Task completed' : `Task · ${task.status}`,
      date: task.updated_at || task.completed_at || task.created_at,
      kind: task.status === 'Completed' ? 'completed' : 'task',
      to: '/tasks',
      read: true,
    }));
    const notificationItems = notifications.map((item) => ({
      id: `notification-${item.id}`,
      title: item.title,
      detail: item.message,
      date: item.created_at || item.scheduled_for,
      kind: 'notification',
      to: '/notifications',
      read: item.is_read,
    }));
    return [...taskItems, ...notificationItems]
      .sort((a, b) => new Date(b.date || 0) - new Date(a.date || 0))
      .slice(0, 6);
  }, [tasks, notifications]);

  const activeCount = stats ? stats.pending + stats.in_progress : null;
  const completedCount = stats?.completed ?? null;
  const nextDeadline = upcomingDeadlines[0];
  const chartColors = {
    purple: '#7955e8',
    cyan: '#20d5e8',
    grid: 'var(--dashboard-grid)',
    axis: 'var(--dashboard-muted)',
  };

  return (
    <div className="dashboard-page space-y-5">
      {error && <AlertBanner variant="error" message={error} />}

      <section className="dashboard-welcome">
        <div>
          <p className="dashboard-eyebrow">{formatGreetingDate()}</p>
          <h2>{getGreetingPhrase()}, {firstName}</h2>
          <p className="dashboard-muted">
            {user?.persona === 'student'
              ? 'Your daily priorities, study progress, and upcoming deadlines at a glance.'
              : 'Your work, projects, and personal priorities at a glance.'}
          </p>
        </div>
        <button type="button" onClick={openCreateTask} className="dashboard-add-button">
          <Plus aria-hidden="true" size={17} /> Add task
        </button>
      </section>

      <section className="dashboard-metrics" aria-label="Planner metrics">
        <article className="dashboard-metric">
          <div className="dashboard-metric-top">
            <div>
              <p className="dashboard-metric-label">Active tasks</p>
              <p className="dashboard-metric-value">{loading ? '—' : activeCount ?? '—'}</p>
            </div>
            <span className="dashboard-metric-icon metric-purple"><ListTodo size={19} /></span>
          </div>
          <div className="dashboard-metric-bottom">
            <p>{stats ? `${stats.in_progress} in progress` : 'Current open work'}</p>
            <MiniBars data={trend.slice(-7).map((item) => item.created)} color="linear-gradient(180deg,#a78bfa,#7955e8)" label="Created tasks" />
          </div>
        </article>

        <article className="dashboard-metric">
          <div className="dashboard-metric-top">
            <div>
              <p className="dashboard-metric-label">Completed tasks</p>
              <p className="dashboard-metric-value">{loading ? '—' : completedCount ?? '—'}</p>
            </div>
            <span className="dashboard-metric-icon metric-mint"><CheckCircle2 size={19} /></span>
          </div>
          <div className="dashboard-metric-bottom">
            <p>{stats ? `${stats.completion_rate}% completion rate` : 'Your saved progress'}</p>
            <MiniBars data={trend.slice(-7).map((item) => item.completed)} color="linear-gradient(180deg,#20d5e8,#10b9b0)" label="Completed tasks" />
          </div>
        </article>

        <article className="dashboard-metric">
          <div className="dashboard-metric-top">
            <div>
              <p className="dashboard-metric-label">Upcoming deadlines</p>
              <p className="dashboard-metric-value">{loading ? '—' : upcomingDeadlines.length}</p>
            </div>
            <span className="dashboard-metric-icon metric-cyan"><CalendarClock size={19} /></span>
          </div>
          <div className="dashboard-metric-bottom">
            <p className="dashboard-deadline-helper">
              {nextDeadline ? `Next: ${nextDeadline.title}` : 'No upcoming deadlines'}
            </p>
            <MiniBars data={trend.slice(-7).map((item) => item.created)} color="linear-gradient(180deg,#399bff,#4820a8)" label="Planner activity" />
          </div>
        </article>
      </section>

      <section className="dashboard-main-grid">
        <article className="dashboard-panel dashboard-analytics">
          <div className="dashboard-panel-heading">
            <div>
              <p className="dashboard-eyebrow">YOUR PRODUCTIVITY</p>
              <h3>Progress over time</h3>
              <p className="dashboard-muted">Created and completed tasks from your planner.</p>
            </div>
            <div className="dashboard-range-control" role="group" aria-label="Chart date range">
              {[7, 30].map((days) => (
                <button
                  type="button"
                  key={days}
                  aria-pressed={range === days}
                  className={range === days ? 'selected' : ''}
                  onClick={() => setRange(days)}
                >
                  {days === 7 ? '7 days' : '30 days'}
                </button>
              ))}
            </div>
          </div>

          <div className="dashboard-chart-legend">
            <span><i className="legend-purple" /> Completed</span>
            <span><i className="legend-cyan" /> Created</span>
            {analytics && (
              <span className="dashboard-adherence">
                <TrendingUp size={14} /> {analytics.schedule.adherence}% schedule adherence
              </span>
            )}
          </div>
          {tasks.length === 0 && !loading ? (
            <EmptyState
              icon={Activity}
              title="No tasks yet"
              description="As you create and complete tasks, your real daily activity will appear here."
              action={<Link to="/tasks" className="dashboard-inline-link">Create your first task <ArrowUpRight size={14} /></Link>}
              className="dashboard-chart-empty"
            />
          ) : (
            <div className="dashboard-chart-wrap" aria-label={`Task progress for the last ${range} days`}>
              <ResponsiveContainer width="100%" height="100%" minWidth={250} minHeight={200}>
                <AreaChart data={trend} margin={{ top: 12, right: 8, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="completedGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#7955e8" stopOpacity={0.34} />
                      <stop offset="95%" stopColor="#7955e8" stopOpacity={0.02} />
                    </linearGradient>
                    <linearGradient id="createdGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#20d5e8" stopOpacity={0.24} />
                      <stop offset="95%" stopColor="#20d5e8" stopOpacity={0.01} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid vertical={false} stroke={chartColors.grid} strokeDasharray="4 5" />
                  <XAxis
                    dataKey="day"
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: chartColors.axis, fontSize: 11 }}
                    interval={range === 7 ? 0 : 4}
                  />
                  <YAxis allowDecimals={false} axisLine={false} tickLine={false} tick={{ fill: chartColors.axis, fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{ borderRadius: 14, border: '1px solid var(--dashboard-border)', background: 'var(--dashboard-surface)', color: 'var(--dashboard-ink)', boxShadow: '0 12px 30px rgba(8,13,27,0.28)' }}
                    labelStyle={{ color: 'var(--dashboard-ink)', fontWeight: 600 }}
                  />
                  <Area type="monotone" dataKey="created" name="Created" stroke={chartColors.cyan} strokeWidth={2} fill="url(#createdGradient)" />
                  <Area type="monotone" dataKey="completed" name="Completed" stroke={chartColors.purple} strokeWidth={3} fill="url(#completedGradient)" activeDot={{ r: 5 }} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}

          <div className="dashboard-chart-foot">
            <span><Clock3 size={14} /> {analytics ? `${analytics.schedule.scheduled_items} scheduled items in this range` : 'Based on authenticated planner records'}</span>
            <Link to="/analytics" className="dashboard-inline-link">Full analytics <ArrowUpRight size={14} /></Link>
          </div>
        </article>

        <aside className="dashboard-panel dashboard-activity">
          <div className="dashboard-panel-heading">
            <div>
              <p className="dashboard-eyebrow">KEEP IN THE LOOP</p>
              <h3>Recent activity</h3>
            </div>
            <Link to="/notifications" className="dashboard-icon-link" aria-label="View all notifications">
              <Bell size={17} />
            </Link>
          </div>
          {activityError && <p className="dashboard-activity-warning">{activityError}</p>}
          {activity.length === 0 ? (
            <EmptyState
              icon={Activity}
              title="Nothing new yet"
              description="Task updates and reminders will appear here."
              className="dashboard-activity-empty"
            />
          ) : (
            <div className="dashboard-activity-list">
              {activity.map((item) => {
                const Icon = item.kind === 'completed' ? CheckCircle2 : item.kind === 'notification' ? Bell : ListTodo;
                return (
                  <Link to={item.to} key={item.id} className="dashboard-activity-item">
                    <span className={`dashboard-activity-icon ${item.kind}`}>
                      <Icon size={15} />
                    </span>
                    <span className="dashboard-activity-copy">
                      <strong>{item.title}</strong>
                      <small>{item.detail}</small>
                      <time dateTime={item.date || undefined}>{formatActivityTime(item.date)}</time>
                    </span>
                    {!item.read && <i className="dashboard-unread-dot" aria-label="Unread" />}
                  </Link>
                );
              })}
            </div>
          )}
          <Link to="/tasks" className="dashboard-activity-footer">Open task list <ArrowUpRight size={14} /></Link>
        </aside>
      </section>

      <section className="dashboard-panel dashboard-task-panel" aria-labelledby="dashboard-tasks-heading">
        <div className="dashboard-panel-heading">
          <div>
            <p className="dashboard-eyebrow">QUICK ACTIONS</p>
            <h3 id="dashboard-tasks-heading">Your active tasks</h3>
          </div>
          <Link to="/tasks" className="dashboard-inline-link">All tasks <ArrowUpRight size={14} /></Link>
        </div>
        {tasks.filter((task) => task.status !== 'Completed' && task.status !== 'Cancelled').length === 0 ? (
          <p className="dashboard-task-empty">No active tasks. Add one to get started.</p>
        ) : (
          <div className="dashboard-task-list">
            {tasks
              .filter((task) => task.status !== 'Completed' && task.status !== 'Cancelled')
              .slice(0, 5)
              .map((task) => (
                <div className="dashboard-task-row" key={task.id}>
                  <div className="dashboard-task-copy">
                    <strong>{task.title}</strong>
                    <span>{task.deadline ? `Due ${formatActivityTime(task.deadline)}` : task.status}</span>
                  </div>
                  <div className="dashboard-task-actions">
                    <button
                      type="button"
                      onClick={() => openEditTask(task)}
                      aria-label={`Edit ${task.title}`}
                    >
                      <Pencil size={15} />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleCompleteTask(task)}
                      disabled={Boolean(completingTaskId)}
                      aria-label={`Complete ${task.title}`}
                    >
                      <CheckCircle2 size={16} />
                    </button>
                  </div>
                </div>
              ))}
          </div>
        )}
      </section>

      {(activeGoals.length > 0 || categoryStats.length > 0) && (
        <section className="dashboard-secondary-grid">
          {activeGoals.length > 0 && (
            <article className="dashboard-panel dashboard-goals-panel">
              <div className="dashboard-panel-heading">
                <div><p className="dashboard-eyebrow">LONG-TERM PROGRESS</p><h3>Active goals</h3></div>
                <Link to="/goals" className="dashboard-inline-link">All goals <ArrowUpRight size={14} /></Link>
              </div>
              <div className="dashboard-goals-list">
                {activeGoals.map((goal) => (
                  <div key={goal.id}>
                    <div><span>{goal.title}</span><strong>{goal.progress_percentage}%</strong></div>
                    <div className="dashboard-goal-track"><i style={{ width: `${Math.max(0, Math.min(100, goal.progress_percentage))}%` }} /></div>
                  </div>
                ))}
              </div>
            </article>
          )}
          {categoryStats.length > 0 && (
            <article className="dashboard-panel dashboard-category-panel">
              <div className="dashboard-panel-heading">
                <div><p className="dashboard-eyebrow">TASK MIX</p><h3>Category productivity</h3></div>
                <Link to="/tasks" className="dashboard-inline-link">Tasks <ArrowUpRight size={14} /></Link>
              </div>
              <div className="dashboard-category-list">
                {categoryStats.slice(0, 4).map((category) => (
                  <div key={category.category}>
                    <span>{category.category}</span>
                    <div><i style={{ width: `${category.total ? (category.completed / category.total) * 100 : 0}%` }} /></div>
                    <strong>{category.completed}/{category.total}</strong>
                  </div>
                ))}
              </div>
            </article>
          )}
        </section>
      )}

      {user?.persona === 'student' && (
        <section className="dashboard-panel" aria-labelledby="dashboard-study-heading">
          <div className="dashboard-panel-heading">
            <div>
              <p className="dashboard-eyebrow">ACADEMIC PROGRESS</p>
              <h3 id="dashboard-study-heading">Study Planner</h3>
            </div>
            <Link to="/study-planner" className="dashboard-inline-link">
              Open study planner <ArrowUpRight size={14} />
            </Link>
          </div>
          {studyError ? (
            <p role="alert" className="dashboard-activity-warning">{studyError}</p>
          ) : studyAnalytics ? (
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-xl bg-slate-50 p-4">
                <p className="text-sm text-slate-500">Syllabus progress</p>
                <p className="mt-1 text-2xl font-semibold text-slate-900">
                  {studyAnalytics.syllabus_completion_percentage}%
                </p>
              </div>
              <div className="rounded-xl bg-slate-50 p-4">
                <p className="text-sm text-slate-500">Topics remaining</p>
                <p className="mt-1 text-2xl font-semibold text-slate-900">
                  {studyAnalytics.topics_remaining}
                </p>
              </div>
              <div className="rounded-xl bg-slate-50 p-4">
                <p className="text-sm text-slate-500">Next examination</p>
                {studyAnalytics.upcoming_examinations?.[0] ? (
                  <p className="mt-1 font-semibold text-slate-900">
                    {studyAnalytics.upcoming_examinations[0].title}
                    <span className="block text-xs font-normal text-slate-500">
                      {studyAnalytics.upcoming_examinations[0].exam_date}
                    </span>
                  </p>
                ) : (
                  <p className="mt-1 text-sm text-slate-600">No upcoming exam saved</p>
                )}
              </div>
            </div>
          ) : (
            <p className="text-sm text-slate-500">Loading your saved study progress…</p>
          )}
          {studyAnalytics && studyAnalytics.subject_progress?.length === 0 && !studyError && (
            <p className="mt-3 flex items-center gap-2 text-sm text-slate-500">
              <BookOpen size={16} aria-hidden="true" />
              Add subjects and topics to begin tracking syllabus progress.
            </p>
          )}
        </section>
      )}

      <section className="dashboard-ai-launch">
        <div className="dashboard-ai-icon"><Sparkles size={22} /></div>
        <div className="dashboard-ai-copy">
          <p>YOUR PERSONAL PLANNING COPILOT</p>
          <h3>Make your next move with AI</h3>
          <span>Ask about your schedule, get grounded recommendations, or preview a plan. You approve every change.</span>
        </div>
        <Link to="/ai-planner" className="dashboard-ai-button">
          Open AI Planner <ArrowUpRight size={16} />
        </Link>
      </section>

      {taskDialogOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/45 p-4">
          <form
            role="dialog"
            aria-modal="true"
            aria-labelledby="dashboard-task-dialog-title"
            onSubmit={handleTaskSave}
            className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-5 shadow-2xl"
          >
            <div className="mb-5 flex items-start justify-between gap-4">
              <div>
                <h3 id="dashboard-task-dialog-title" className="text-lg font-semibold text-slate-900">
                  {editingTask ? 'Edit task' : 'Create task'}
                </h3>
                <p className="mt-1 text-sm text-slate-500">The task is saved to your planner.</p>
              </div>
              <button
                type="button"
                onClick={() => setTaskDialogOpen(false)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
                aria-label="Close task dialog"
                disabled={taskSaving}
              >
                <span aria-hidden="true">×</span>
              </button>
            </div>
            <label className="mb-4 block text-sm font-medium text-slate-700" htmlFor="dashboard-task-title">
              Task title
              <input
                id="dashboard-task-title"
                className="planner-input mt-1.5"
                value={taskTitle}
                onChange={(event) => setTaskTitle(event.target.value)}
                maxLength={160}
                autoFocus
              />
            </label>
            <label className="mb-4 block text-sm font-medium text-slate-700" htmlFor="dashboard-task-deadline">
              Deadline
              <input
                id="dashboard-task-deadline"
                type="datetime-local"
                className="planner-input mt-1.5"
                value={taskDeadline}
                onChange={(event) => setTaskDeadline(event.target.value)}
              />
            </label>
            {taskDialogError && <p role="alert" className="mb-3 text-sm text-red-600">{taskDialogError}</p>}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                className="planner-btn-secondary"
                onClick={() => setTaskDialogOpen(false)}
                disabled={taskSaving}
              >
                Cancel
              </button>
              <button type="submit" className="planner-btn-primary" disabled={taskSaving}>
                {taskSaving ? 'Saving…' : editingTask ? 'Save changes' : 'Create task'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
