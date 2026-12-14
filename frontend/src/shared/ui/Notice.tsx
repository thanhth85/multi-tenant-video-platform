export type NoticeTone = 'error' | 'warning' | 'success' | 'info';

export function noticeTone(message: string): NoticeTone {
  const text = message.toLowerCase();
  if (/(does not match|no platform account|no tenant account|cannot sign|inactive|blocked|deleted|invalid|fail|error|denied|unavailable|not found|rejected|unable|choose at least|tick at least|enter a username|http \d)/.test(text))
    return 'error';
  if (/(copy the password|only time|attention|could not|needs attention)/.test(text))
    return 'warning';
  if (/(saved|ready|complete|emailed|accepted|is active)/.test(text))
    return 'success';
  return 'info';
}

function splitNotice(message: string) {
  const match = message.match(/^(.*) \[request ([0-9a-fA-F]+)\]\s*$/);
  return { text: (match?.[1] || message).trim(), reference: match?.[2] || '' };
}

export function Notice({ message, onDismiss }: { message: string; onDismiss?: () => void }) {
  if (!message) return null;
  const tone = noticeTone(message);
  const { text, reference } = splitNotice(message);
  return <div className={`notice notice-${tone}`} role={tone === 'error' ? 'alert' : 'status'} aria-live="polite">
    <span>{text}{reference && <small className="notice-ref">Reference {reference}</small>}</span>
    {onDismiss && <button type="button" className="quiet-button" aria-label="Dismiss notice" onClick={onDismiss}>Dismiss</button>}
  </div>;
}
