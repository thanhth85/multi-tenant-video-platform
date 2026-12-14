import { useState, type FormEvent } from 'react';
import { Notice, noticeTone } from '../ui/Notice';

export function SignIn({ area, message, onSignIn }: {
  area: 'platform' | 'tenant'; message: string; onSignIn: (login: string, password: string) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    try { await onSignIn(String(data.get('login') || ''), String(data.get('password') || '')); }
    finally { setBusy(false); }
  }
  return <div className="login-screen"><div className="login-card"><span className="brand-mark">◉</span>
    <span className="eyebrow">{area.toUpperCase()} CONSOLE</span><h1>Video Surveillance Platform</h1>
    <p>Sign in with the username or email for this console.</p>
    <form onSubmit={event => void submit(event)}>
      <label>Username or email <input name="login" required autoComplete="username" maxLength={200} /></label>
      <label>Password <input name="password" type="password" required autoComplete="current-password" maxLength={200} /></label>
      <button disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
    </form>
    {message && (noticeTone(message) === 'info'
      ? <p role="status" className="small-note">{message}</p>
      : <Notice message={message} />)}
  </div></div>;
}
