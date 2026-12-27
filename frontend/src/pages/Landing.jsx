import React from 'react';
import { ArrowRight, LogIn, Sparkles, UserPlus } from 'lucide-react';
import { Link } from 'react-router-dom';
import AuthBackgroundLayout from '../components/auth/AuthBackgroundLayout';
import BrandLogo from '../components/common/BrandLogo';

export default function Landing() {
  return (
    <AuthBackgroundLayout>
      <main className="mx-auto grid min-h-screen w-full max-w-7xl items-center gap-12 px-5 py-12 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(21rem,26rem)] lg:gap-16 lg:px-12">
        <section aria-labelledby="landing-title" className="max-w-2xl">
          <div className="auth-glass-pill inline-flex rounded-2xl px-4 py-2.5">
            <BrandLogo inverted />
          </div>
          <p className="mt-8 text-xs font-bold uppercase tracking-[0.2em] text-[#20d5e8]">
            AI Adaptive Daily Life Planner
          </p>
          <h1
            id="landing-title"
            className="auth-gradient-title mt-4 text-4xl font-extrabold leading-[1.1] tracking-tight sm:text-5xl lg:text-6xl"
          >
            Plan Your Day.
            <br className="hidden sm:block" /> Shape Your Life.
          </h1>
          <p className="mt-5 max-w-xl text-base leading-relaxed text-[#cfd8ec] sm:text-lg">
            Bring tasks, routines, goals, and schedules together in one adaptive planner built
            around your priorities.
          </p>
        </section>

        <aside
          aria-labelledby="landing-auth-title"
          className="auth-glass-panel w-full p-7 sm:p-9"
        >
          <div
            className="flex h-12 w-12 items-center justify-center rounded-2xl text-white shadow-glow"
            style={{ background: 'linear-gradient(135deg, #20d5e8 0%, #399bff 48%, #7955e8 100%)' }}
          >
            <Sparkles className="h-5 w-5" aria-hidden="true" />
          </div>
          <h2 id="landing-auth-title" className="mt-5 text-2xl font-bold tracking-tight text-white">
            Welcome to a more intentional day
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-[#aab3c8]">
            Choose how you would like to continue.
          </p>
          <div className="mt-7 grid gap-3">
            <Link to="/login" className="auth-btn-primary justify-between px-5 py-3.5 text-sm">
              <span className="inline-flex items-center gap-2.5">
                <LogIn className="h-4 w-4" aria-hidden="true" />
                Sign In
              </span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <Link
              to="/register"
              className="auth-btn-secondary justify-between px-5 py-3.5 text-sm"
            >
              <span className="inline-flex items-center gap-2.5">
                <UserPlus className="h-4 w-4" aria-hidden="true" />
                Create Account
              </span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
          <p className="mt-6 text-center text-xs leading-relaxed text-[#aab3c8]">
            Create an account to select your profession and personalize your planner.
          </p>
        </aside>
      </main>
    </AuthBackgroundLayout>
  );
}
