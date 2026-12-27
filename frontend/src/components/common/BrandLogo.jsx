import React from 'react';
import { Sparkles } from 'lucide-react';

export default function BrandLogo({ compact = false, inverted = false }) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <div
        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-white shadow-glow"
        style={{ background: 'linear-gradient(135deg, #20d5e8 0%, #399bff 45%, #7955e8 100%)' }}
      >
        <Sparkles className="h-4 w-4" aria-hidden="true" />
      </div>
      {!compact && (
        <div className="leading-tight">
          <span
            className={`block text-sm font-bold tracking-tight ${
              inverted ? 'text-white' : 'text-slate-900'
            }`}
          >
            Dayflow AI
          </span>
          <span
            className={`block text-[10px] font-semibold uppercase tracking-[0.14em] ${
              inverted ? 'text-[#aab3c8]' : 'text-slate-400'
            }`}
          >
            Adaptive Planner
          </span>
        </div>
      )}
    </div>
  );
}
