import React from 'react';
import { Link } from 'react-router-dom';
import { Mail } from 'lucide-react';
import AuthShell from '../components/auth/AuthShell';

export default function ForgotPassword() {
  return (
    <AuthShell
      title="Password recovery"
      subtitle="Self-service email reset is not yet configured on this backend."
      footer={
        <Link to="/login" className="font-semibold text-[#20d5e8] hover:text-[#7dd3fc] transition-colors">
          Return to sign in
        </Link>
      }
    >
      <div className="rounded-2xl border border-white/15 bg-[#080d1b]/45 p-5 text-center">
        <div
          className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-2xl text-white shadow-glow"
          style={{ background: 'linear-gradient(135deg, #20d5e8 0%, #399bff 48%, #7955e8 100%)' }}
        >
          <Mail className="h-5 w-5" aria-hidden="true" />
        </div>
        <p className="text-sm leading-relaxed text-[#cfd8ec]">
          Password reset emails require SMTP / transactional email integration, which has not been
          connected yet. If you have access to your account settings, contact your administrator or
          register a new test account.
        </p>
        <Link to="/login" className="auth-btn-secondary mt-5">
          Back to Sign In
        </Link>
      </div>
    </AuthShell>
  );
}
