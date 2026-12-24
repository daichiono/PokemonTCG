import js from '@eslint/js';
import ts from 'typescript-eslint';
import globals from 'globals';
import hooks from 'eslint-plugin-react-hooks';
export default ts.config(
  { ignores: ['node_modules/**','.wrangler/**','.pnpm-store/**','.python-deps/**','.venv/**','PokeTCGDashboard/dist/**','test-results/**','PokeTCGSim/test-results/**','playwright-report/**'] },
  js.configs.recommended, ...ts.configs.recommended,
  { languageOptions: { globals: {...globals.node, ...globals.browser} } },
  { files: ['**/*.tsx'], plugins: {'react-hooks':hooks}, rules: hooks.configs.recommended.rules }
);
