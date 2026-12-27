import React from 'react';

export default function StatCard({ label, value, helper, icon: Icon, iconBg = 'bg-slate-100 text-slate-600' }) {
  return (
    <div className="planner-card-hover p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</p>
          <p className="mt-2 text-2xl font-bold tracking-tight text-slate-900">{value}</p>
        </div>
        {Icon && (
          <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl ${iconBg}`}>
            <Icon className="h-4 w-4" aria-hidden="true" />
          </div>
        )}
      </div>
      {helper && <p className="mt-2.5 text-xs text-slate-500">{helper}</p>}
    </div>
  );
}
