import { fileURLToPath } from 'node:url';
import { defineConfig, loadEnv, searchForWorkspaceRoot } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const frontend = fileURLToPath(new URL('.', import.meta.url));
  const shared = fileURLToPath(new URL('../shared/', import.meta.url));
  const env = loadEnv(mode, frontend, ['VITE_POSTCODE_', 'POSTCODE_']);
  const proxy = env.VITE_POSTCODE_MODE === 'api'
    ? { '/api': { target: env.POSTCODE_API_ORIGIN || 'http://127.0.0.1:8000' } }
    : undefined;

  return {
    plugins: [react()],
    server: { fs: { allow: [searchForWorkspaceRoot(frontend), shared] }, proxy },
    preview: { proxy },
  };
});
