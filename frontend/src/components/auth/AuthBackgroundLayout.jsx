import React from 'react';

const AUTH_BG_URL = '/auth-bg.jpg';

/**
 * Shared seamless background wrapper for Welcome, Sign In, Create Account, and Password Recovery.
 * Uses the user's uploaded background stored locally at /auth-bg.jpg.
 */
export default function AuthBackgroundLayout({ children }) {
  return (
    <div className="auth-canvas">
      <div
        aria-hidden="true"
        className="auth-bg-layer"
        style={{ backgroundImage: `url('${AUTH_BG_URL}')` }}
      />
      <div aria-hidden="true" className="auth-bg-scrim" />
      <div className="relative z-10 min-h-screen flex flex-col">{children}</div>
    </div>
  );
}
