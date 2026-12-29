import { expect, test } from 'bun:test';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const entry = fileURLToPath(new URL('../src/index.ts', import.meta.url));

test('an unknown log level reports the configuration error instead of starting silently', () => {
  const run = spawnSync(process.execPath, [entry], {
    encoding: 'utf8',
    env: { NODE_ENV: 'production', LOG_LEVEL: 'verbose' },
  });
  expect(run.status).toBe(1);
  expect(run.stderr).toContain('LOG_LEVEL must be');
});

test('the default log level still emits the startup message', () => {
  const run = spawnSync(process.execPath, [entry], {
    encoding: 'utf8',
    env: { NODE_ENV: 'production' },
  });
  expect(run.status).toBe(0);
  expect(run.stdout).toContain('Application started');
});
