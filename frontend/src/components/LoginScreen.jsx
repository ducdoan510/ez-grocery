import { useState } from 'react';
import { Leaf, RefreshCw, Sparkles, Users } from 'lucide-react';
import { api } from '../api/client';

export default function LoginScreen({
  authConfig,
  inviteToken,
  authError,
  onLoggedIn,
  onRetryConfig,
}) {
  const [email, setEmail] = useState('');
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(authError || '');

  const handleGoogleSignIn = () => {
    const nextPath = inviteToken ? `/invite/${inviteToken}` : '/';
    window.location.href = `/api/auth/google/login?next=${encodeURIComponent(nextPath)}`;
  };

  const handleDevSubmit = async (targetEmail, targetName) => {
    setBusy(true);
    setError('');
    try {
      const user = await api.devLogin(targetEmail, targetName);
      onLoggedIn(user);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const backendUnavailable = !authConfig;
  const googleReady = Boolean(authConfig?.google_oauth_enabled);
  const devEnabled = authConfig ? Boolean(authConfig.allow_dev_auth) : false;

  return (
    <main className="login-page">
      <div className="login-card">
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', marginBottom: '1rem' }}>
          <span className="brand-icon">
            <Leaf size={18} />
          </span>
          <span className="brand-mark">ez-grocery</span>
        </div>

        <h1 style={{ fontSize: '1.85rem', lineHeight: 1.15, marginBottom: '0.5rem' }}>
          Your shared family pantry, simplified.
        </h1>
        <p style={{ color: 'var(--ink-secondary)', marginBottom: '1.4rem', fontSize: '0.94rem' }}>
          Log groceries on hand, save favorite recipes, brainstorm meals from what you already own,
          and calculate exact shopping lists together.
        </p>

        {inviteToken && (
          <div
            style={{
              background: 'var(--herb-50)',
              border: '1px solid #c9e1d2',
              borderRadius: 'var(--radius-sm)',
              padding: '0.7rem 0.9rem',
              marginBottom: '1.1rem',
              fontSize: '0.86rem',
              color: 'var(--herb-700)',
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem',
            }}
          >
            <Users size={16} />
            <span>Sign in to accept your shared kitchen invitation.</span>
          </div>
        )}

        {backendUnavailable && (
          <div
            style={{
              background: 'var(--amber-100)',
              color: 'var(--amber-700)',
              borderRadius: 'var(--radius-sm)',
              padding: '0.75rem 0.9rem',
              fontSize: '0.86rem',
              marginBottom: '1rem',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '0.75rem',
            }}
          >
            <span>Cannot reach the backend API yet. Make sure the FastAPI server is running.</span>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onRetryConfig}
            >
              <RefreshCw size={13} />
              Retry
            </button>
          </div>
        )}

        {error && (
          <div
            style={{
              background: 'var(--danger-100)',
              color: 'var(--danger-600)',
              borderRadius: 'var(--radius-sm)',
              padding: '0.65rem 0.85rem',
              fontSize: '0.86rem',
              marginBottom: '1rem',
            }}
          >
            {error}
          </div>
        )}

        {devEnabled && !googleReady && (
          <div style={{ marginBottom: '1.2rem' }}>
            <p
              style={{
                fontSize: '0.84rem',
                fontWeight: 600,
                color: 'var(--herb-700)',
                marginBottom: '0.55rem',
              }}
            >
              Quick Sign-In (Ready to use now)
            </p>
            <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.75rem' }}>
              <button
                id="btn-dev-alice"
                type="button"
                className="btn btn-primary"
                style={{ flex: 1 }}
                disabled={busy}
                onClick={() => handleDevSubmit('alice@family.local', 'Alice Doan')}
              >
                <Sparkles size={15} />
                {busy ? 'Signing in...' : 'Alice (Demo)'}
              </button>
              <button
                id="btn-dev-bob"
                type="button"
                className="btn btn-secondary"
                style={{ flex: 1 }}
                disabled={busy}
                onClick={() => handleDevSubmit('bob@family.local', 'Bob Doan')}
              >
                <Users size={15} />
                Bob (Family)
              </button>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (email.trim()) handleDevSubmit(email.trim(), name.trim() || undefined);
              }}
              style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}
            >
              <input
                id="input-dev-email"
                className="input"
                type="email"
                placeholder="Or enter any email (e.g. mom@gmail.com)"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
              <div style={{ display: 'flex', gap: '0.5rem' }}>
                <input
                  id="input-dev-name"
                  className="input"
                  type="text"
                  placeholder="Display name (optional)"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
                <button
                  id="btn-dev-submit"
                  type="submit"
                  className="btn btn-primary"
                  disabled={busy || !email.trim()}
                >
                  Sign In
                </button>
              </div>
            </form>

            <div className="divider-text">Google OAuth</div>
          </div>
        )}

        <button
          id="btn-google-signin"
          type="button"
          className="google-btn"
          disabled={!googleReady || busy}
          onClick={handleGoogleSignIn}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
            <path
              fill="#4285F4"
              d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.3h6.45a5.52 5.52 0 0 1-2.39 3.62v3h3.87c2.26-2.08 3.56-5.15 3.56-8.65z"
            />
            <path
              fill="#34A853"
              d="M12 24c3.24 0 5.95-1.07 7.93-2.91l-3.87-3c-1.07.72-2.44 1.15-4.06 1.15-3.12 0-5.77-2.11-6.72-4.95H1.28v3.1A12 12 0 0 0 12 24z"
            />
            <path
              fill="#FBBC05"
              d="M5.28 14.29A7.2 7.2 0 0 1 4.9 12c0-.79.14-1.56.38-2.29v-3.1H1.28A12 12 0 0 0 0 12c0 1.94.46 3.77 1.28 5.39l4-3.1z"
            />
            <path
              fill="#EA4335"
              d="M12 4.76c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.28 6.61l4 3.1c.95-2.84 3.6-4.95 6.72-4.95z"
            />
          </svg>
          <span>Continue with Google</span>
        </button>

        {!googleReady && !backendUnavailable && (
          <p style={{ fontSize: '0.78rem', color: 'var(--ink-muted)', marginTop: '0.5rem' }}>
            Google Sign-In unlocks automatically once <code>GOOGLE_CLIENT_ID</code> and{' '}
            <code>GOOGLE_CLIENT_SECRET</code> are set in <code>backend/.env</code>.
          </p>
        )}

        {devEnabled && googleReady && (
          <>
            <div className="divider-text">Local Dev Sign-In</div>
            <div style={{ display: 'flex', gap: '0.5rem' }}>
              <button
                id="btn-dev-alice"
                type="button"
                className="btn btn-secondary btn-sm"
                style={{ flex: 1 }}
                disabled={busy}
                onClick={() => handleDevSubmit('alice@family.local', 'Alice Doan')}
              >
                <Sparkles size={14} />
                Alice (Demo)
              </button>
              <button
                id="btn-dev-bob"
                type="button"
                className="btn btn-secondary btn-sm"
                style={{ flex: 1 }}
                disabled={busy}
                onClick={() => handleDevSubmit('bob@family.local', 'Bob Doan')}
              >
                <Users size={14} />
                Bob (Family)
              </button>
            </div>
          </>
        )}
      </div>
    </main>
  );
}
