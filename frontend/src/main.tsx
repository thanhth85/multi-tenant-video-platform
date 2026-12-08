import { createRoot } from 'react-dom/client';
import './styles.css';

const current=import.meta.env.VITE_CONSOLE==='platform'
  ? import('./PlatformApp') : import('./TenantApp');
void current.then(({default:App})=>createRoot(document.getElementById('root')!).render(<App/>));
