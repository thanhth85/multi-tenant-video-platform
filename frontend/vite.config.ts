import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({mode})=>{
  const platform=loadEnv(mode,'.','VITE_').VITE_CONSOLE==='platform';
  const proxy:Record<string,string> = platform
    ? {'/api/v1/platform': 'http://platform-api:8000'}
    : {'/api/v1/tenant': 'http://tenant-api:8000',
       '/api/v1/tenants': 'http://tenant-api:8000',
       '/api/v1/plans': 'http://tenant-api:8000'};
  return {
  plugins: [react()],
  server: {
    port: platform?5174:5173,
    strictPort: true,
    proxy,
  },
}});
