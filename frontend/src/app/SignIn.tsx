import { beginLogin } from './auth';
import type { Config } from '../shared/api/client';

export function SignIn({area,config,message}:{area:'platform'|'tenant';config?:Config;message:string}) {
  return <div className="login-screen"><div className="login-card"><span className="brand-mark">◉</span>
    <span className="eyebrow">{area.toUpperCase()} CONSOLE</span><h1>Video Surveillance Platform</h1>
    <p>Sign in to open the console available to your role.</p>
    <button disabled={!config} onClick={()=>config&&void beginLogin(config)}>Sign in with OIDC</button>
    <p role="status" aria-live="polite" className="small-note">{message}</p>
  </div></div>;
}
