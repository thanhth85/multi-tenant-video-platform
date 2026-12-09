import { createRoot } from 'react-dom/client';
import './styles.css';

const current=import.meta.env.VITE_CONSOLE==='platform'
  ? import('./apps/platform/App') : import('./apps/tenant/App');
void current.then(({default:App})=>createRoot(document.getElementById('root')!).render(<App/>));
