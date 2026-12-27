import React from 'react';

const PRIORITY_STYLES = {
  Critical: 'bg-rose-500/15 text-rose-600 ring-rose-500/30',
  High: 'bg-amber-500/15 text-amber-600 ring-amber-500/30',
  Medium: 'bg-violet-500/15 text-violet-600 ring-violet-500/30',
  Low: 'bg-slate-500/15 text-slate-500 ring-slate-400/30',
};

const STATUS_STYLES = {
  Pending: 'bg-slate-500/15 text-slate-600',
  'In Progress': 'bg-sky-500/15 text-sky-600',
  Completed: 'bg-teal-500/15 text-teal-600',
  Postponed: 'bg-purple-500/15 text-purple-600',
  Overdue: 'bg-rose-500/15 text-rose-600',
  Active: 'bg-sky-500/15 text-sky-600',
  Paused: 'bg-slate-500/15 text-slate-500',
};

export function PriorityBadge({ priority }) {
  const cls = PRIORITY_STYLES[priority] || PRIORITY_STYLES.Medium;
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${cls}`}>
      {priority}
    </span>
  );
}

export function StatusBadge({ status }) {
  const cls = STATUS_STYLES[status] || STATUS_STYLES.Pending;
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${cls}`}>
      {status}
    </span>
  );
}
