import React from 'react';
import { ArrowLeft } from 'lucide-react';
import { Link } from 'react-router-dom';
import BrandLogo from '../common/BrandLogo';
import AuthBackgroundLayout from './AuthBackgroundLayout';

export default function AuthShell({ title, subtitle, children, footer }) {
  return (
    <AuthBackgroundLayout>
      <header className="px-6 py-5 flex items-center justify-between max-w-6xl w-full mx-auto">
        <Link
          to="/"
          aria-label="Go to homepage"
          className="auth-glass-pill inline-flex items-center rounded-2xl px-3.5 py-2 transition-transform hover:-translate-y-0.5"
        >
          <BrandLogo inverted />
        </Link>
        <Link
          to="/"
          className="auth-glass-pill inline-flex items-center gap-2 rounded-full px-4 py-2 text-xs font-semibold text-[#e6ecfa] transition-all hover:border-[#20d5e8]/50 hover:text-white"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to home
        </Link>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 py-8">
        <div className="w-full max-w-md">
          <div className="auth-glass-panel p-7 sm:p-8">
            <div className="mb-6">
              <h1 className="auth-gradient-title text-2xl sm:text-[1.7rem] font-bold tracking-tight">
                {title}
              </h1>
              {subtitle && <p className="mt-1.5 text-sm text-[#aab3c8]">{subtitle}</p>}
            </div>
            {children}
          </div>
          {footer && <div className="mt-5 text-center text-sm text-[#aab3c8]">{footer}</div>}
        </div>
      </main>
    </AuthBackgroundLayout>
  );
}
