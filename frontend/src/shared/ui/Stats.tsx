import type { ReactNode } from 'react';

export function StatCard({ label, value, note, tone }: { label: string; value: ReactNode; note?: string; tone?: 'good'|'bad'|'warn' }) {
  return <article className="stat-card"><span className="eyebrow">{label}</span>
    <strong className={`stat-value ${tone||''}`}>{value}</strong><small>{note}</small></article>;
}

export function UsageBar({ value, max, label }: { value: number; max: number; label: string }) {
  const pct=max>0?Math.round(value/max*100):0;
  return <div className="meter"><div className="meter-label"><strong>{label}</strong><span>{pct}%</span></div>
    <div className="meter-track" role="progressbar" aria-label={label} aria-valuenow={value}
      aria-valuemin={0} aria-valuemax={Math.max(1,max)}><span style={{width:`${Math.min(100,pct)}%`}} /></div>
    <small>{value.toLocaleString()} / {max.toLocaleString()}</small></div>;
}

export function StatusBadge({ state }: { state: string }) {
  return <span className={`status-badge status-${state}`}><span aria-hidden="true" className="status-dot"/>
    {state.replaceAll('_',' ')}</span>;
}
