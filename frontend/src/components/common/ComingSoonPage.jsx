import React from 'react';
import { Clock, ArrowLeft } from 'lucide-react';
import { Link } from 'react-router-dom';

export default function ComingSoonPage({ icon: Icon, title, phaseLabel, description, highlights = [] }) {
  return (
    <div className="mx-auto max-w-3xl">
      <div className="planner-card p-8 sm:p-10">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
            {Icon ? <Icon className="h-5 w-5" /> : <Clock className="h-5 w-5" />}
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600">
            <Clock className="h-3.5 w-3.5" aria-hidden="true" />
            Scheduled for {phaseLabel}
          </span>
        </div>

        <h2 className="mt-5 text-2xl font-semibold tracking-tight text-slate-900">{title}</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-600">{description}</p>

        {highlights.length > 0 && (
          <div className="mt-6 rounded-xl border border-slate-200/80 bg-slate-50/70 p-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Planned Capabilities
            </p>
            <ul className="mt-3 grid gap-2 sm:grid-cols-2">
              {highlights.map((item) => (
                <li key={item} className="flex items-start gap-2 text-sm text-slate-700">
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-600" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="mt-7 flex flex-wrap gap-3">
          <Link to="/dashboard" className="planner-btn-secondary">
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Back to Dashboard
          </Link>
          <Link to="/settings" className="planner-btn-primary">
            Review Preferences
          </Link>
        </div>
      </div>
    </div>
  );
}
