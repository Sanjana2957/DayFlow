import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  Calendar,
  CheckCircle2,
  Clock,
  Coffee,
  History,
  Lightbulb,
  Loader2,
  Lock,
  Plus,
  RefreshCw,
  Send,
  Sparkles,
  User,
  X,
} from 'lucide-react';
import AlertBanner from '../components/common/AlertBanner';
import { PriorityBadge } from '../components/common/Badges';
import { useAuth } from '../context/AuthContext';
import EmptyState from '../components/common/EmptyState';
import LoadingSpinner from '../components/common/LoadingSpinner';
import { extractApiError } from '../services/api';
import { fetchAIRecommendations, getAIStatus, sendAIChat } from '../services/aiService';
import {
  approveSchedule,
  generateSchedule,
  getDailySchedule,
  getScheduleHistory,
} from '../services/plannerService';
import { createTask, deleteTask, updateTask } from '../services/taskService';
import {
  applyStudySchedule,
  createSubject,
  createTopic,
  createStudySession,
  listSubjects,
} from '../services/studyService';
import { isStudentPersona } from '../utils/personas';

const todayIso = () => new Date().toISOString().slice(0, 10);
const ReactMarkdown = React.lazy(() => import('react-markdown'));

const EXAMPLE_COMMANDS = [
  'Plan my day with three hours of studying.',
  'Add a two-hour mathematics task for tomorrow.',
  'I have an exam next Friday. Create a revision plan.',
  'Move my unfinished assignments to tomorrow.',
  'What should I prioritize today?',
];

function formatLocalTime(iso, tz) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleTimeString(undefined, {
      hour: '2-digit',
      minute: '2-digit',
      timeZone: tz || undefined,
    });
  } catch {
    return new Date(iso).toLocaleTimeString(undefined, {
      hour: '2-digit',
      minute: '2-digit',
    });
  }
}

const ITEM_TYPE_STYLES = {
  task: 'border-l-brand-600 bg-white',
  break: 'border-l-emerald-500 bg-emerald-50/40',
  appointment: 'border-l-red-500 bg-red-50/40',
  routine: 'border-l-sky-500 bg-sky-50/40',
  completed: 'border-l-slate-400 bg-slate-50',
};

export default function AIPlanner() {
  const { user } = useAuth();
  const studentProfile = isStudentPersona(user);
  const [selectedDate, setSelectedDate] = useState(todayIso());
  const [savedSchedule, setSavedSchedule] = useState(null);
  const [previewSchedule, setPreviewSchedule] = useState(null);
  const [studyPreview, setStudyPreview] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [approving, setApproving] = useState(false);
  const [approvingStudy, setApprovingStudy] = useState(false);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  // Phase 7 assistant state
  const [aiStatus, setAiStatus] = useState(null);
  const [aiStatusError, setAiStatusError] = useState(false);
  const [chatInput, setChatInput] = useState('');
  const [chatSending, setChatSending] = useState(false);
  const [chatError, setChatError] = useState('');
  const [messages, setMessages] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [recsLoading, setRecsLoading] = useState(false);
  const [recsFallback, setRecsFallback] = useState(false);
  const [savingTaskKey, setSavingTaskKey] = useState('');
  const [savingActionKey, setSavingActionKey] = useState('');
  const [completedActionKeys, setCompletedActionKeys] = useState([]);
  const [dismissedActionKeys, setDismissedActionKeys] = useState([]);
  const [pendingCommand, setPendingCommand] = useState(null);

  const loadDay = useCallback(async (dateStr, version = null) => {
    setLoading(true);
    setError('');
    try {
      const [daily, hist] = await Promise.all([
        getDailySchedule(dateStr, version),
        getScheduleHistory(dateStr),
      ]);
      setSavedSchedule(daily);
      setHistory(hist || []);
    } catch (err) {
      setError(extractApiError(err, 'Failed to load schedule.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setPreviewSchedule(null);
    loadDay(selectedDate);
  }, [selectedDate, loadDay]);

  useEffect(() => {
    getAIStatus()
      .then((status) => {
        setAiStatus(status);
        setAiStatusError(false);
      })
      .catch(() => {
        setAiStatus(null);
        setAiStatusError(true);
      });
  }, []);

  const handleGenerate = async () => {
    setError('');
    setFeedback('');
    setGenerating(true);
    try {
      const preview = await generateSchedule({ schedule_date: selectedDate });
      setPreviewSchedule(preview);
    } catch (err) {
      setError(extractApiError(err, 'Failed to generate schedule preview.'));
    } finally {
      setGenerating(false);
    }
  };

  const handleApprove = async () => {
    if (!previewSchedule) return;
    setError('');
    setFeedback('');
    setApproving(true);
    try {
      const saved = await approveSchedule({
        schedule_date: previewSchedule.schedule_date,
        timezone: previewSchedule.timezone,
        feasible: previewSchedule.feasible,
        total_scheduled_minutes: previewSchedule.total_scheduled_minutes,
        total_break_minutes: previewSchedule.total_break_minutes,
        available_minutes: previewSchedule.available_minutes,
        items: previewSchedule.items,
        unscheduled: previewSchedule.unscheduled,
        conflicts: previewSchedule.conflicts,
        summary: previewSchedule.summary,
      });
      setPreviewSchedule(null);
      setSavedSchedule(saved);
      setFeedback(`Schedule approved and saved as Version ${saved.version}.`);
      const hist = await getScheduleHistory(selectedDate);
      setHistory(hist || []);
    } catch (err) {
      setError(extractApiError(err, 'Could not approve schedule.'));
    } finally {
      setApproving(false);
    }
  };

  const handleApproveStudyPreview = async () => {
    if (!studyPreview || approvingStudy) return;
    setError('');
    setFeedback('');
    setApprovingStudy(true);
    try {
      if (studyPreview.preview_token) {
        await applyStudySchedule({
          preview_token: studyPreview.preview_token,
          items: [],
        });
      } else {
        const subjectName = studyPreview.subject_name || 'General Study';
        let subject;
        try {
          subject = await createSubject({
            name: subjectName,
            description: 'Created from an approved AI revision-plan preview.',
            difficulty: 'Medium',
            confidence: 50,
            priority: 'High',
          });
        } catch (err) {
          if (!String(extractApiError(err, '')).toLowerCase().includes('already exists')) throw err;
          const subjects = await listSubjects();
          subject = subjects.find((item) => item.name.toLowerCase() === subjectName.toLowerCase());
        }
        if (!subject) throw new Error('Could not resolve the study subject.');

        const topic = await createTopic({
          subject_id: subject.id,
          title: `${subjectName} revision plan`,
          description: 'Editable revision outline generated by the AI Planner.',
          priority: 'High',
          difficulty: 'Medium',
          estimated_duration_minutes: 45,
          progress: 0,
          confidence: 50,
          status: 'Pending',
        });
        for (const day of studyPreview.days || []) {
          for (const item of day.items || []) {
            const start = new Date(item.start_utc);
            const end = new Date(item.end_utc);
            const duration = Math.max(5, Math.round((end - start) / 60000));
            await createStudySession({
              topic_id: topic.id,
              scheduled_date: day.date,
              start_time: item.start_utc,
              end_time: item.end_utc,
              status: 'Scheduled',
              duration_minutes: duration,
            });
          }
        }
      }
      setFeedback('Revision-plan preview approved and study sessions saved.');
      setStudyPreview(null);
    } catch (err) {
      setError(extractApiError(err, 'Could not approve the revision-plan preview.'));
    } finally {
      setApprovingStudy(false);
    }
  };

  const handleRejectStudyPreview = () => {
    setStudyPreview(null);
    setFeedback('Revision-plan preview rejected. Nothing was saved.');
  };

  const handleSendChat = async (textOverride = null) => {
    const message = (textOverride ?? chatInput).trim();
    if (!message || chatSending) return;
    setChatError('');
    if (!textOverride) setChatInput('');

    const userMsg = { id: `u-${Date.now()}`, role: 'user', text: message };
    const conversationHistory = messages
      .slice(-8)
      .map(({ role, text }) => ({ role, content: text }));
    setMessages((prev) => [...prev, userMsg]);
    setChatSending(true);
    try {
      const resp = await sendAIChat({
        message,
        schedule_date: selectedDate,
        previous_command: pendingCommand,
        history: conversationHistory,
      });
      if (!['conversation', 'planner_action', 'clarification'].includes(resp?.response_type)) {
        setChatError(
          'The AI backend returned an incompatible response format. Verify it is serving this project version.'
        );
        return;
      }

      const aiMsg = {
        id: `a-${Date.now()}`,
        role: 'assistant',
        text: resp.reply,
        responseType: resp.response_type,
        source: resp.source,
        fallbackUsed: resp.fallback_used,
        warning: resp.warning,
        structured: resp.structured_command,
        studyPreview: resp.study_preview,
        taskActionPreview: resp.task_action_preview,
        recommendations: resp.recommendations || [],
      };
      setMessages((prev) => [...prev, aiMsg]);
      setPendingCommand(
        resp.structured_command?.needs_clarification
          ? resp.structured_command
          : null
      );

      if (resp.schedule_preview) {
        setPreviewSchedule(resp.schedule_preview);
      }
      if (resp.study_preview) {
        setStudyPreview(resp.study_preview);
      } else if (resp.response_type === 'conversation' || resp.response_type === 'clarification') {
        setStudyPreview(null);
      }
      if (resp.recommendations?.length) {
        setRecommendations(resp.recommendations);
        setRecsFallback(Boolean(resp.fallback_used));
      }
    } catch (err) {
      setChatError(extractApiError(err, 'Failed to process your request.'));
    } finally {
      setChatSending(false);
    }
  };

  const handleLoadRecommendations = async () => {
    setChatError('');
    setRecsLoading(true);
    try {
      const data = await fetchAIRecommendations();
      setRecommendations(data.recommendations || []);
      setRecsFallback(Boolean(data.fallback_used));
    } catch (err) {
      setChatError(extractApiError(err, 'Unable to load recommendations.'));
    } finally {
      setRecsLoading(false);
    }
  };

  const handleConfirmExtractedTask = async (task, key) => {
    if (completedActionKeys.includes(key) || savingTaskKey === key) return;
    setSavingTaskKey(key);
    setError('');
    try {
      const deadlineIso = task.deadline ? `${task.deadline}T17:00:00Z` : null;
      await createTask({
        title: task.title,
        description: task.description || '',
        category: task.category || 'Personal',
        priority: task.priority || 'Medium',
        estimated_duration_minutes: task.estimated_duration_minutes || 60,
        deadline: deadlineIso,
        start_time: task.start_time || null,
        is_fixed: Boolean(task.is_fixed),
      });
      setCompletedActionKeys((previous) =>
        previous.includes(key) ? previous : [...previous, key]
      );
      setFeedback(`Saved extracted task "${task.title}" to your task list.`);
    } catch (err) {
      setError(extractApiError(err, 'Could not save extracted task.'));
    } finally {
      setSavingTaskKey('');
    }
  };

  const handleConfirmTaskAction = async (preview, key) => {
    setSavingActionKey(key);
    setError('');
    try {
      if (preview.action === 'delete') {
        await deleteTask(preview.task_id, preview.title);
        setFeedback(`Deleted task "${preview.title}".`);
      } else {
        await updateTask(preview.task_id, preview.proposed_changes);
        setFeedback(`Updated task "${preview.title}".`);
      }
      setCompletedActionKeys((previous) => [...previous, key]);
    } catch (err) {
      setError(extractApiError(err, 'Could not apply the confirmed task change.'));
    } finally {
      setSavingActionKey('');
    }
  };

  const renderAssistantMarkdown = (text) => (
    <React.Suspense fallback={<p className="whitespace-pre-wrap">{text}</p>}>
      <ReactMarkdown
        components={{
          p: ({ children }) => <p className="mb-2 last:mb-0 whitespace-pre-wrap">{children}</p>,
          ul: ({ children }) => <ul className="mb-2 list-disc space-y-1 pl-5">{children}</ul>,
          ol: ({ children }) => <ol className="mb-2 list-decimal space-y-1 pl-5">{children}</ol>,
          li: ({ children }) => <li>{children}</li>,
          h1: ({ children }) => <h4 className="mb-2 text-sm font-bold">{children}</h4>,
          h2: ({ children }) => <h4 className="mb-2 text-sm font-bold">{children}</h4>,
          h3: ({ children }) => <h4 className="mb-1 text-xs font-bold">{children}</h4>,
          pre: ({ children }) => (
            <pre className="my-2 overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs text-slate-100">
              {children}
            </pre>
          ),
          code: ({ children, className }) => (
            <code className={`${className || ''} rounded bg-slate-100 px-1 py-0.5 font-mono text-[0.95em]`}>
              {children}
            </code>
          ),
          a: ({ children, href }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="text-brand-700 underline"
            >
              {children}
            </a>
          ),
        }}
      >
        {text}
      </ReactMarkdown>
    </React.Suspense>
  );

  const activeSchedule = previewSchedule || savedSchedule;
  const isPreview = Boolean(previewSchedule);
  const hasErrors = activeSchedule?.conflicts?.some((c) => c.severity === 'error');

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-xl font-semibold tracking-tight text-slate-900">
              AI Planner &amp; Assistant
            </h2>
            {(aiStatus || aiStatusError) && (
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                  aiStatus?.configured
                    ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200'
                    : aiStatusError
                      ? 'bg-slate-100 text-slate-700 ring-1 ring-slate-200'
                      : 'bg-amber-50 text-amber-800 ring-1 ring-amber-200'
                }`}
              >
                <Sparkles className="h-3 w-3" />
                {aiStatusError
                  ? 'AI provider status unavailable'
                  : aiStatus.configured
                    ? `Groq configured · ${aiStatus.model}`
                    : 'Deterministic fallback · Groq key missing'}
              </span>
            )}
          </div>
          <p className="text-sm text-slate-500">
            Ask general questions or work with your planner. Proposed planner changes always need
            your confirmation.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="planner-input w-auto"
            aria-label="Schedule date"
          />
          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating}
            className="planner-btn-primary"
          >
            {generating ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Calendar className="h-4 w-4" />
            )}
            {isPreview ? 'Regenerate Preview' : 'Generate Daily Schedule'}
          </button>
        </div>
      </div>

      <AlertBanner variant="error" message={error} />
      <AlertBanner variant="success" message={feedback} />

      {/* Natural-Language Chat Assistant */}
      <section className="planner-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-white">
              <Bot className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Natural-Language Assistant</h3>
              <p className="text-xs text-slate-500">
                General conversation, learning, writing, coding help, and planner-aware assistance.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleLoadRecommendations}
            disabled={recsLoading}
            className="planner-btn-secondary py-1.5 text-xs"
          >
            {recsLoading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Lightbulb className="h-3.5 w-3.5" />
            )}
            Get Recommendations
          </button>
        </div>

        {/* Optional prompt examples */}
        <p className="text-[11px] font-medium text-slate-500">Optional examples:</p>
        <div className="flex flex-wrap gap-2">
          {EXAMPLE_COMMANDS
            .filter((command) => studentProfile || !/studying|exam|revision/i.test(command))
            .map((cmd) => (
            <button
              key={cmd}
              type="button"
              onClick={() => handleSendChat(cmd)}
              disabled={chatSending}
              className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-600 hover:bg-brand-50 hover:border-brand-200 hover:text-brand-700 transition-colors"
            >
              {cmd}
            </button>
          ))}
        </div>

        <AlertBanner variant="error" message={chatError} />

        {/* Conversation History */}
        {messages.length > 0 && (
          <div className="max-h-[34rem] overflow-y-auto space-y-3 rounded-xl border border-slate-100 bg-slate-50/70 p-3.5">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`flex gap-2.5 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                {m.role === 'assistant' && (
                  <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand-100 text-brand-700">
                    <Bot className="h-3.5 w-3.5" />
                  </div>
                )}
                <div
                  className={`max-w-[85%] rounded-xl px-3.5 py-2.5 text-xs leading-relaxed ${
                    m.role === 'user'
                      ? 'bg-brand-600 text-white'
                      : 'bg-white border border-slate-200/80 text-slate-700'
                  }`}
                >
                  {m.role === 'assistant' && m.responseType === 'conversation' && (
                    <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                      {m.source === 'groq' ? 'General answer' : 'General-answer mode unavailable'}
                    </p>
                  )}
                  {m.role === 'assistant' ? (
                    <div className="text-xs leading-relaxed">
                      {renderAssistantMarkdown(m.text)}
                    </div>
                  ) : (
                    <p className="whitespace-pre-wrap">{m.text}</p>
                  )}
                  {m.role === 'assistant' && m.structured && (
                    <div className="mt-2 border-t border-slate-100 pt-2 space-y-1.5 text-[11px] text-slate-500">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-700">
                          {m.responseType === 'clarification'
                            ? 'Clarification'
                            : `Planner action preview · ${m.structured.intent}`}
                        </span>
                        {m.fallbackUsed && (
                          <span className="rounded bg-amber-50 px-1.5 py-0.5 font-medium text-amber-700">
                            fallback parser
                          </span>
                        )}
                      </div>

                      {m.structured.extracted_tasks?.length > 0 && (
                        <div className="mt-2 space-y-1.5">
                          {m.structured.extracted_tasks.map((t, i) => {
                            const key = `${m.id}-${i}`;
                            return (
                              <div
                                key={key}
                                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200/80 bg-slate-50 px-2.5 py-2"
                              >
                                <div>
                                  <p className="font-semibold text-slate-800">{t.title}</p>
                                  <p className="text-[11px] text-slate-500">
                                    {t.category} · {t.priority} ·{' '}
                                    {t.estimated_duration_minutes
                                      ? `${t.estimated_duration_minutes} min`
                                      : 'duration missing'}
                                  </p>
                                </div>
                                {!m.structured.needs_clarification &&
                                  t.estimated_duration_minutes &&
                                  (completedActionKeys.includes(key) ? (
                                    <span className="inline-flex items-center gap-1 rounded-full bg-teal-500/15 px-3 py-1 text-[11px] font-semibold text-teal-600 ring-1 ring-inset ring-teal-500/30">
                                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                                      Saved
                                    </span>
                                  ) : (
                                    <button
                                      type="button"
                                      disabled={savingTaskKey === key}
                                      onClick={() => handleConfirmExtractedTask(t, key)}
                                      className="inline-flex items-center gap-1 rounded-md bg-brand-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-brand-700 disabled:opacity-60"
                                    >
                                      {savingTaskKey === key ? (
                                        <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                                      ) : (
                                        <Plus className="h-3 w-3" aria-hidden="true" />
                                      )}
                                      {savingTaskKey === key ? 'Saving...' : 'Confirm & Save Task'}
                                    </button>
                                  ))}
                              </div>
                            );
                          })}
                        </div>
                      )}
                      {m.role === 'assistant' && m.studyPreview && (
                        <div className="mt-3 space-y-3 rounded-lg border border-brand-100 bg-brand-50/40 p-3 text-[11px]">
                          <div>
                            <p className="font-semibold text-slate-900">
                              Revision-plan preview: {m.studyPreview.subject_name || 'Study'}
                            </p>
                            <p className="mt-1 text-slate-600">
                              {m.studyPreview.start_date} through {m.studyPreview.end_date}
                            </p>
                            {m.studyPreview.summary?.reason && (
                              <p className="mt-1 text-slate-600">{m.studyPreview.summary.reason}</p>
                            )}
                          </div>
                          {m.studyPreview.days?.length > 0 && (
                            <div className="max-h-48 space-y-2 overflow-y-auto">
                              {m.studyPreview.days.slice(0, 14).map((day) => (
                                <div key={day.date} className="rounded-md border border-slate-200 bg-white p-2">
                                  <p className="font-medium text-slate-800">{day.date}</p>
                                  {(day.items || []).map((item, index) => (
                                    <p key={`${day.date}-${index}`} className="mt-1 text-slate-600">
                                      {item.title}
                                      {item.start_utc && item.end_utc
                                        ? ` · ${formatLocalTime(item.start_utc, 'UTC')}–${formatLocalTime(item.end_utc, 'UTC')}`
                                        : ''}
                                    </p>
                                  ))}
                                </div>
                              ))}
                            </div>
                          )}
                          {m.id === messages[messages.length - 1]?.id && (
                            <div className="flex flex-wrap justify-end gap-2">
                              <button
                                type="button"
                                onClick={handleRejectStudyPreview}
                                disabled={approvingStudy}
                                className="planner-btn-secondary py-1.5 text-xs"
                              >
                                Reject Preview
                              </button>
                              <button
                                type="button"
                                onClick={handleApproveStudyPreview}
                                disabled={approvingStudy}
                                className="planner-btn-primary py-1.5 text-xs"
                              >
                                {approvingStudy ? (
                                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                ) : (
                                  <CheckCircle2 className="h-3.5 w-3.5" />
                                )}
                                Approve & Save Sessions
                              </button>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                  {m.role === 'assistant' && m.taskActionPreview && (
                    <div className="mt-2 space-y-2 border-t border-slate-100 pt-2 text-[11px]">
                      <p className="font-semibold text-slate-800">
                        {m.taskActionPreview.action === 'delete' ? 'Task to delete' : 'Task changes'}
                        : {m.taskActionPreview.title}
                      </p>
                      {m.taskActionPreview.action === 'delete' ? (
                        <p className="text-slate-600">This task will be permanently removed from your task list.</p>
                      ) : (
                        <ul className="space-y-1">
                          {Object.entries(m.taskActionPreview.proposed_changes).map(([field, value]) => {
                            const current = m.taskActionPreview.current_values[field];
                            const formatValue = (entry) =>
                              Array.isArray(entry) ? entry.join(', ') : entry ?? '—';
                            return (
                              <li key={field} className="text-slate-600">
                                <span className="font-medium">{field.replaceAll('_', ' ')}:</span>{' '}
                                {formatValue(current)} → {formatValue(value)}
                              </li>
                            );
                          })}
                        </ul>
                      )}
                      {completedActionKeys.includes(`${m.id}-task-action`) ? (
                        <span className="inline-flex items-center gap-1 font-medium text-emerald-700">
                          <CheckCircle2 className="h-3 w-3" />
                          Confirmed by the backend
                        </span>
                      ) : dismissedActionKeys.includes(`${m.id}-task-action`) ? (
                        <span className="font-medium text-slate-500">Cancelled</span>
                      ) : (
                        <div className="flex flex-wrap gap-2">
                          <button
                            type="button"
                            disabled={savingActionKey === `${m.id}-task-action`}
                            onClick={() => handleConfirmTaskAction(
                              m.taskActionPreview,
                              `${m.id}-task-action`
                            )}
                            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium text-white ${
                              m.taskActionPreview.action === 'delete'
                                ? 'bg-red-600 hover:bg-red-700'
                                : 'bg-brand-600 hover:bg-brand-700'
                            }`}
                          >
                            {savingActionKey === `${m.id}-task-action`
                              ? 'Saving...'
                              : m.taskActionPreview.action === 'delete'
                                ? 'Confirm & Delete Task'
                                : 'Confirm & Update Task'}
                          </button>
                          <button
                            type="button"
                            onClick={() => setDismissedActionKeys((previous) => [
                              ...previous,
                              `${m.id}-task-action`,
                            ])}
                            className="rounded-md border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                          >
                            Cancel
                          </button>
                        </div>
                      )}
                    </div>
                  )}
                  {m.warning && <p className="mt-1.5 text-[11px] text-amber-700">{m.warning}</p>}
                </div>
                {m.role === 'user' && (
                  <div className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-600">
                    <User className="h-3.5 w-3.5" />
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Chat Input Form */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSendChat();
          }}
          className="flex gap-2"
        >
          <input
            type="text"
            value={chatInput}
            onChange={(e) => setChatInput(e.target.value)}
            placeholder="Ask me anything, or ask about your planner..."
            className="planner-input flex-1"
            aria-label="Ask AI planner"
          />
          <button
            type="submit"
            disabled={chatSending || !chatInput.trim()}
            className="planner-btn-primary shrink-0"
          >
            {chatSending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
            Send
          </button>
        </form>
      </section>

      {/* Contextual Recommendations */}
      {recommendations.length > 0 && (
        <section className="planner-card p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Lightbulb className="h-4 w-4 text-brand-600" />
              Recommendations (Grounded in Your Records)
            </h3>
            {recsFallback && (
              <span className="rounded bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700">
                Deterministic fallback
              </span>
            )}
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {recommendations.map((rec, idx) => (
              <div
                key={`${rec.title}-${idx}`}
                className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5 space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-semibold text-slate-900">{rec.title}</p>
                  <PriorityBadge priority={rec.priority} />
                </div>
                <p className="text-xs text-slate-600">{rec.reason}</p>
                <p className="text-[11px] text-brand-700">{rec.action_hint}</p>
                <p className="text-[10px] text-slate-400">Source: {rec.grounded_in}</p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Preview Action Banner */}
      {isPreview && (
        <div className="planner-card border-amber-300 bg-amber-50/70 p-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-sm font-semibold text-amber-900">Preview Mode — Not Saved Yet</p>
            <p className="text-xs text-amber-800">
              Review tasks, breaks, conflicts, and unscheduled items before approving.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setPreviewSchedule(null)}
              className="planner-btn-secondary py-2"
            >
              <X className="h-4 w-4" />
              Cancel Preview
            </button>
            <button
              type="button"
              onClick={handleGenerate}
              disabled={generating}
              className="planner-btn-secondary py-2"
            >
              <RefreshCw className="h-4 w-4" />
              Regenerate
            </button>
            <button
              type="button"
              onClick={handleApprove}
              disabled={approving || hasErrors}
              className="planner-btn-primary py-2"
            >
              {approving ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <CheckCircle2 className="h-4 w-4" />
              )}
              Approve Schedule
            </button>
          </div>
        </div>
      )}

      {loading ? (
        <LoadingSpinner label="Loading schedule..." />
      ) : !activeSchedule ? (
        <EmptyState
          icon={Calendar}
          title="No saved schedule for this date"
          description="Use the AI chat above or click 'Generate Daily Schedule' to preview an optimized, conflict-free plan."
          action={
            <button type="button" onClick={handleGenerate} className="planner-btn-primary">
              <Calendar className="h-4 w-4" />
              Generate Daily Schedule
            </button>
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Timeline */}
          <div className="lg:col-span-2 space-y-4">
            <div className="planner-card p-4 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-600">
              <div className="flex flex-wrap items-center gap-4">
                <span>
                  Status:{' '}
                  <strong className="uppercase text-slate-900">{activeSchedule.status}</strong>
                  {activeSchedule.version ? ` (v${activeSchedule.version})` : ''}
                </span>
                <span>
                  Scheduled: <strong>{activeSchedule.total_scheduled_minutes} min</strong>
                </span>
                <span>
                  Breaks: <strong>{activeSchedule.total_break_minutes} min</strong>
                </span>
                <span>
                  TZ: <strong>{activeSchedule.timezone}</strong>
                </span>
              </div>
              <span
                className={`rounded-full px-2.5 py-0.5 font-medium ${
                  activeSchedule.feasible
                    ? 'bg-emerald-50 text-emerald-700'
                    : 'bg-amber-50 text-amber-700'
                }`}
              >
                {activeSchedule.feasible ? 'Feasible' : 'Needs Review'}
              </span>
            </div>

            {activeSchedule.items.length === 0 ? (
              <EmptyState
                icon={Clock}
                title="No activities scheduled"
                description="Add pending tasks or active routines to populate your daily timeline."
              />
            ) : (
              <div className="space-y-2.5">
                {activeSchedule.items.map((item, idx) => (
                  <div
                    key={`${item.item_type}-${item.task_id || idx}-${item.start_utc}`}
                    className={`rounded-xl border border-slate-200/80 border-l-4 p-4 shadow-sm ${
                      ITEM_TYPE_STYLES[item.item_type] || ITEM_TYPE_STYLES.task
                    }`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          {item.item_type === 'break' && (
                            <Coffee className="h-3.5 w-3.5 text-emerald-600" />
                          )}
                          {item.locked && <Lock className="h-3.5 w-3.5 text-slate-500" />}
                          <h3 className="text-sm font-semibold text-slate-900">{item.title}</h3>
                          {item.priority && <PriorityBadge priority={item.priority} />}
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium uppercase text-slate-600">
                            {item.item_type}
                          </span>
                        </div>
                        {item.explanation && (
                          <p className="mt-1 text-xs text-slate-500">{item.explanation}</p>
                        )}
                      </div>
                      <div className="text-right shrink-0">
                        <p className="text-xs font-semibold text-slate-800">
                          {formatLocalTime(item.start_utc, activeSchedule.timezone)} –{' '}
                          {formatLocalTime(item.end_utc, activeSchedule.timezone)}
                        </p>
                        <p className="text-[11px] text-slate-500">{item.category}</p>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Right Sidebar: Conflicts, Unscheduled, Version History */}
          <div className="space-y-5">
            <div className="planner-card p-5">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <AlertTriangle className="h-4 w-4 text-amber-500" />
                Conflicts ({activeSchedule.conflicts?.length || 0})
              </h3>
              {!activeSchedule.conflicts?.length ? (
                <p className="mt-2 text-xs text-emerald-700">
                  No conflicts detected. All scheduled items respect commitments and availability.
                </p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {activeSchedule.conflicts.map((c, idx) => (
                    <li
                      key={`${c.conflict_type}-${idx}`}
                      className={`rounded-lg border px-3 py-2 text-xs ${
                        c.severity === 'error'
                          ? 'border-red-200 bg-red-50 text-red-800'
                          : 'border-amber-200 bg-amber-50 text-amber-800'
                      }`}
                    >
                      {c.message}
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="planner-card p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                Unscheduled Tasks ({activeSchedule.unscheduled?.length || 0})
              </h3>
              {!activeSchedule.unscheduled?.length ? (
                <p className="mt-2 text-xs text-slate-500">All candidate tasks fit into today.</p>
              ) : (
                <ul className="mt-3 space-y-2.5">
                  {activeSchedule.unscheduled.map((u) => (
                    <li
                      key={u.task_id}
                      className="rounded-lg border border-slate-200/80 bg-slate-50 p-3"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-800">{u.title}</span>
                        <PriorityBadge priority={u.priority} />
                      </div>
                      <p className="mt-1 text-[11px] text-slate-600">{u.reason}</p>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="planner-card p-5">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <History className="h-4 w-4 text-slate-400" />
                Version History ({history.length})
              </h3>
              {history.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">No approved versions saved yet.</p>
              ) : (
                <ul className="mt-3 space-y-1.5">
                  {history.map((h) => (
                    <li key={h.id}>
                      <button
                        type="button"
                        onClick={() => {
                          setPreviewSchedule(null);
                          loadDay(selectedDate, h.version);
                        }}
                        className="flex w-full items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-left text-xs hover:bg-slate-50"
                      >
                        <span className="font-medium text-slate-800">
                          Version {h.version}{' '}
                          <span className="uppercase text-[10px] text-slate-500">({h.status})</span>
                        </span>
                        <span className="text-slate-500">{h.total_scheduled_minutes}m</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
