import React from 'react';

export default function EmptyState({ icon: Icon, title, description, action, className = '' }) {
  return (
    <div
      className={`flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200/80 bg-slate-50/60 px-6 py-10 text-center ${className}`}
    >
      {Icon && (
        <div
          className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl text-white shadow-glow"
          style={{ background: 'linear-gradient(135deg, rgba(16,185,176,0.9), rgba(57,155,255,0.9), rgba(121,85,232,0.9))' }}
        >
          <Icon className="h-5 w-5" aria-hidden="true" />
        </div>
      )}
      <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
      {description && (
        <p className="mt-1 max-w-sm text-xs leading-relaxed text-slate-500">{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
