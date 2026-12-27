import React from 'react';
import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';

const STYLES = {
  error: {
    box: 'border-rose-500/35 bg-rose-500/12 text-rose-200 [.app-shell:not(.theme-dark)_&]:text-rose-800 [.app-shell:not(.theme-dark)_&]:bg-rose-50 [.app-shell:not(.theme-dark)_&]:border-rose-200',
    icon: AlertCircle,
  },
  success: {
    box: 'border-teal-500/35 bg-teal-500/12 text-teal-100 [.app-shell:not(.theme-dark)_&]:text-teal-800 [.app-shell:not(.theme-dark)_&]:bg-teal-50 [.app-shell:not(.theme-dark)_&]:border-teal-200',
    icon: CheckCircle2,
  },
  info: {
    box: 'border-sky-500/35 bg-sky-500/12 text-sky-100 [.app-shell:not(.theme-dark)_&]:text-sky-800 [.app-shell:not(.theme-dark)_&]:bg-sky-50 [.app-shell:not(.theme-dark)_&]:border-sky-200',
    icon: Info,
  },
};

export default function AlertBanner({ variant = 'info', type, message, className = '', onDismiss }) {
  if (!message) return null;
  const resolvedVariant = variant !== 'info' ? variant : (type || 'info');
  const { box, icon: Icon } = STYLES[resolvedVariant] || STYLES.info;

  return (
    <div
      role={resolvedVariant === 'error' ? 'alert' : 'status'}
      className={`flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-sm backdrop-blur-sm ${box} ${className}`}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <span className="flex-1">{message}</span>
      {onDismiss && (
        <button type="button" onClick={onDismiss} className="rounded-full p-0.5 opacity-70 hover:opacity-100" aria-label="Dismiss alert">
          <X className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  );
}
