import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Bell,
  BookOpen,
  CalendarClock,
  Check,
  CheckCheck,
  ExternalLink,
  Sparkles,
  Target,
  Trash2,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import AlertBanner from '../components/common/AlertBanner';
import EmptyState from '../components/common/EmptyState';
import LoadingSpinner from '../components/common/LoadingSpinner';
import { extractApiError } from '../services/api';
import {
  deleteNotification,
  generateRecommendationNotifications,
  generateReminders,
  getNotificationPath,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  NOTIFICATIONS_UPDATED_EVENT,
} from '../services/notificationService';
import { isStudentPersona } from '../utils/personas';

const FILTERS = [
  { id: 'all', label: 'All' },
  { id: 'unread', label: 'Unread' },
  { id: 'tasks', label: 'Tasks' },
  { id: 'goals', label: 'Goals' },
  { id: 'study', label: 'Study' },
  { id: 'reminders', label: 'Reminders' },
];

const CATEGORY_STYLE = {
  tasks: { label: 'Task', Icon: Check, color: 'bg-violet-100 text-violet-700' },
  appointments: { label: 'Appointment', Icon: CalendarClock, color: 'bg-cyan-100 text-cyan-700' },
  schedule: { label: 'Schedule', Icon: CalendarClock, color: 'bg-cyan-100 text-cyan-700' },
  goals: { label: 'Goal', Icon: Target, color: 'bg-emerald-100 text-emerald-700' },
  habits: { label: 'Habit', Icon: Bell, color: 'bg-amber-100 text-amber-700' },
  exams: { label: 'Examination', Icon: BookOpen, color: 'bg-rose-100 text-rose-700' },
  study: { label: 'Study', Icon: BookOpen, color: 'bg-indigo-100 text-indigo-700' },
  planner: { label: 'Planner insight', Icon: Sparkles, color: 'bg-fuchsia-100 text-fuchsia-700' },
};

const PRIORITY_STYLE = {
  critical: 'border-l-4 border-l-red-500',
  high: 'border-l-4 border-l-amber-500',
  normal: 'border-l-4 border-l-transparent',
  low: 'border-l-4 border-l-slate-300',
};

function matchesFilter(item, filter) {
  if (filter === 'unread') return !item.is_read;
  if (filter === 'tasks') return item.category === 'tasks';
  if (filter === 'goals') return item.category === 'goals';
  if (filter === 'study') return item.category === 'study' || item.category === 'exams';
  if (filter === 'reminders') {
    return ['appointments', 'schedule', 'habits', 'planner'].includes(item.category);
  }
  return true;
}

function notificationDate(item) {
  const date = new Date(item.scheduled_for || item.created_at);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString();
}

export default function Notifications() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const studentProfile = isStudentPersona(user);
  const visibleFilters = FILTERS.filter((option) => studentProfile || option.id !== 'study');
  const [items, setItems] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [filter, setFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [actionBusy, setActionBusy] = useState('');

  const applyNotificationData = useCallback((data) => {
    const visible = (data.items || []).filter(
      (item) => studentProfile || !['study', 'exams'].includes(item.category),
    );
    setItems(visible);
    setUnreadCount(visible.filter((item) => !item.is_read).length);
  }, [studentProfile]);

  const loadItems = useCallback(async () => {
    const data = await listNotifications(false);
    applyNotificationData(data);
  }, [applyNotificationData]);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      setError('');
      try {
        await generateReminders();
      } catch (err) {
        if (active) setError(extractApiError(err, 'Could not check planner reminders.'));
      }
      try {
        const data = await listNotifications(false);
        if (active) {
          applyNotificationData(data);
        }
      } catch (err) {
        if (active) setError(extractApiError(err, 'Failed to load notifications.'));
      } finally {
        if (active) setLoading(false);
      }
    };
    load();
    return () => { active = false; };
  }, [applyNotificationData]);

  useEffect(() => {
    let active = true;
    let requestInFlight = false;
    const refresh = async () => {
      if (!active || requestInFlight) return;
      requestInFlight = true;
      try {
        const data = await listNotifications(false);
        if (active) {
          applyNotificationData(data);
        }
      } catch (err) {
        if (active) setError(extractApiError(err, 'Failed to refresh notifications.'));
      } finally {
        requestInFlight = false;
      }
    };
    const handleVisibility = () => {
      if (document.visibilityState === 'visible') refresh();
    };
    const pollTimer = window.setInterval(() => {
      if (document.visibilityState === 'visible') refresh();
    }, 15000);
    window.addEventListener(NOTIFICATIONS_UPDATED_EVENT, refresh);
    window.addEventListener('focus', refresh);
    document.addEventListener('visibilitychange', handleVisibility);
    return () => {
      active = false;
      window.clearInterval(pollTimer);
      window.removeEventListener(NOTIFICATIONS_UPDATED_EVENT, refresh);
      window.removeEventListener('focus', refresh);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [applyNotificationData]);

  const visibleItems = useMemo(
    () => items.filter(
      (item) => (studentProfile || !['study', 'exams'].includes(item.category))
        && matchesFilter(item, filter),
    ),
    [items, filter, studentProfile],
  );

  const handleGenerate = async () => {
    if (actionBusy) return;
    setActionBusy('generate');
    setError('');
    try {
      const result = await generateReminders();
      setFeedback(`Reminder check complete: ${result.created || 0} new notification(s).`);
      await loadItems();
    } catch (err) {
      setError(extractApiError(err, 'Failed to check reminders.'));
    } finally {
      setActionBusy('');
    }
  };

  const handleRecommendations = async () => {
    if (actionBusy) return;
    setActionBusy('recommendations');
    setError('');
    setFeedback('');
    try {
      const result = await generateRecommendationNotifications();
      await loadItems();
      if (result.warning && result.created === 0) {
        setFeedback(result.warning);
      } else {
        const provider = result.source === 'groq' && !result.fallback_used
          ? 'Groq AI'
          : 'grounded deterministic fallback';
        setFeedback(`${result.created || 0} planner recommendation notification(s) generated using ${provider}.${result.warning ? ` ${result.warning}` : ''}`);
      }
    } catch (err) {
      setError(extractApiError(err, 'Failed to generate planner recommendations.'));
    } finally {
      setActionBusy('');
    }
  };

  const handleRead = async (item) => {
    if (actionBusy) return false;
    if (item.is_read) return true;
    setActionBusy(`read:${item.id}`);
    setError('');
    try {
      await markNotificationRead(item.id);
      setItems((current) => current.map((entry) => (
        entry.id === item.id ? { ...entry, is_read: true } : entry
      )));
      setUnreadCount((count) => Math.max(0, count - 1));
      return true;
    } catch (err) {
      setError(extractApiError(err, 'Failed to mark notification as read.'));
      return false;
    } finally {
      setActionBusy('');
    }
  };

  const handleOpen = async (item) => {
    if (actionBusy) return;
    if (!await handleRead(item)) return;
    navigate(getNotificationPath(item));
  };

  const handleReadAll = async () => {
    if (actionBusy || !unreadCount) return;
    setActionBusy('read-all');
    setError('');
    try {
      await markAllNotificationsRead();
      setItems((current) => current.map((item) => ({ ...item, is_read: true })));
      setUnreadCount(0);
      setFeedback('All notifications marked as read.');
    } catch (err) {
      setError(extractApiError(err, 'Failed to mark notifications as read.'));
    } finally {
      setActionBusy('');
    }
  };

  const handleDismiss = async (item) => {
    if (actionBusy) return;
    setActionBusy(`dismiss:${item.id}`);
    setError('');
    try {
      await deleteNotification(item.id);
      setItems((current) => current.filter((entry) => entry.id !== item.id));
      if (!item.is_read) setUnreadCount((count) => Math.max(0, count - 1));
    } catch (err) {
      setError(extractApiError(err, 'Failed to dismiss notification.'));
    } finally {
      setActionBusy('');
    }
  };

  if (loading) return <LoadingSpinner label="Checking planner reminders..." />;

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      {error && <AlertBanner type="error" message={error} onDismiss={() => setError('')} />}
      {feedback && <AlertBanner type="info" message={feedback} onDismiss={() => setFeedback('')} />}

      <section className="planner-card flex flex-wrap items-center justify-between gap-4 p-5 sm:p-6">
        <div>
          <div className="flex items-center gap-2">
            <Bell className="h-5 w-5 text-brand-600" aria-hidden="true" />
            <h2 className="text-xl font-semibold text-slate-900">Notifications</h2>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {unreadCount} unread · Based on your planner records and preferences
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="planner-btn-secondary"
            onClick={handleGenerate}
            disabled={Boolean(actionBusy)}
          >
            {actionBusy === 'generate' ? 'Checking...' : 'Check reminders'}
          </button>
          <button
            type="button"
            className="planner-btn-secondary"
            onClick={handleRecommendations}
            disabled={Boolean(actionBusy)}
          >
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            {actionBusy === 'recommendations' ? 'Generating...' : 'AI recommendations'}
          </button>
          <button
            type="button"
            className="planner-btn-primary"
            onClick={handleReadAll}
            disabled={!unreadCount || Boolean(actionBusy)}
          >
            <CheckCheck className="h-4 w-4" aria-hidden="true" />
            Mark all read
          </button>
        </div>
      </section>

      <nav className="flex flex-wrap gap-2" aria-label="Notification filters">
        {visibleFilters.map((option) => (
          <button
            key={option.id}
            type="button"
            onClick={() => setFilter(option.id)}
            aria-pressed={filter === option.id}
            className={`rounded-full border px-3.5 py-2 text-sm font-medium transition-colors ${
              filter === option.id
                ? 'border-brand-600 bg-brand-600 text-white'
                : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
            }`}
          >
            {option.label}
          </button>
        ))}
      </nav>

      {visibleItems.length === 0 ? (
        <EmptyState
          icon={Bell}
          title={items.length === 0 ? 'You’re all caught up' : 'No matching notifications'}
          description={items.length === 0
            ? 'Upcoming deadlines, schedule reminders, and relevant planner updates will appear here when your records call for them.'
            : 'Try another filter to see more of your planner notifications.'}
        />
      ) : (
        <div className="space-y-3">
          {visibleItems.map((item) => {
            const category = CATEGORY_STYLE[item.category] || CATEGORY_STYLE.planner;
            const Icon = category.Icon;
            const priority = (item.priority || 'normal').toLowerCase();
            return (
              <article
                key={item.id}
                className={`planner-card flex items-start gap-3 p-4 sm:gap-4 sm:p-5 ${PRIORITY_STYLE[priority] || PRIORITY_STYLE.normal} ${
                  item.is_read ? 'opacity-80' : 'ring-1 ring-brand-100'
                }`}
              >
                <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${category.color}`}>
                  <Icon className="h-5 w-5" aria-hidden="true" />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className={`font-semibold ${item.is_read ? 'text-slate-700' : 'text-slate-900'}`}>
                      {item.title}
                    </h3>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs capitalize text-slate-600">
                      {category.label}
                    </span>
                    {priority === 'high' || priority === 'critical' ? (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium capitalize text-amber-800">
                        {priority} priority
                      </span>
                    ) : null}
                    {!item.is_read && (
                      <span className="h-2 w-2 rounded-full bg-brand-600" aria-label="Unread" />
                    )}
                  </div>
                  <p className="mt-1 text-sm leading-6 text-slate-600">{item.message}</p>
                  <p className="mt-2 text-xs text-slate-400">{notificationDate(item)}</p>
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <button
                    type="button"
                    onClick={() => handleOpen(item)}
                    disabled={Boolean(actionBusy)}
                    className="rounded-lg p-2 text-slate-500 transition-colors hover:bg-brand-50 hover:text-brand-700 disabled:opacity-50"
                    aria-label={`Open ${item.title}`}
                    title="Open related planner item"
                  >
                    <ExternalLink className="h-4 w-4" aria-hidden="true" />
                  </button>
                  {!item.is_read && (
                    <button
                      type="button"
                      onClick={() => handleRead(item)}
                      disabled={Boolean(actionBusy)}
                      className="rounded-lg p-2 text-slate-500 transition-colors hover:bg-emerald-50 hover:text-emerald-700 disabled:opacity-50"
                      aria-label={`Mark ${item.title} as read`}
                      title="Mark as read"
                    >
                      <Check className="h-4 w-4" aria-hidden="true" />
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleDismiss(item)}
                    disabled={Boolean(actionBusy)}
                    className="rounded-lg p-2 text-slate-400 transition-colors hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                    aria-label={`Dismiss ${item.title}`}
                    title="Dismiss"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
