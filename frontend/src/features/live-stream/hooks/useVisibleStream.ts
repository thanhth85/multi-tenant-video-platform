import { useEffect, useRef, useState } from 'react';
export function useVisibleStream() {
  const container = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const observer = new IntersectionObserver(entries => setVisible(Boolean(entries[0]?.isIntersecting)), { threshold: 0.1 });
    if (container.current) observer.observe(container.current);
    return () => observer.disconnect();
  }, []);
  return { container, visible };
}
