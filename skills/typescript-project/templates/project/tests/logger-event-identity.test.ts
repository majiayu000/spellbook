import { expect, test } from 'bun:test';
import { spawnSync } from 'node:child_process';

test('production events keep their own identity when metadata contains the same keys', () => {
  const loggerUrl = new URL('../src/lib/logger.ts', import.meta.url).href;
  const script = `
    import { createLogger } from ${JSON.stringify(loggerUrl)};
    const log = createLogger('ingestion').child({ level: 'debug', service: 'fixture', recordId: 42 });
    log.error('save failed', { message: 'draft', timestamp: null, code: 'E_FIXTURE' });
    log.info('job done', { recordId: 43 });
    log.debug('filtered');
  `;
  const run = spawnSync(process.execPath, ['--eval', script], {
    env: { NODE_ENV: 'production', LOG_LEVEL: 'info' },
    encoding: 'utf8',
  });
  expect(run.status).toBe(0);
  const error = JSON.parse(run.stderr.trim());
  const info = JSON.parse(run.stdout.trim());
  for (const entry of [error, info]) {
    expect(entry.service).toBe('app');
    expect(entry.module).toBe('ingestion');
    expect(typeof entry.timestamp).toBe('string');
    expect(new Date(entry.timestamp).toISOString()).toBe(entry.timestamp);
  }
  expect(error).toMatchObject({ level: 'error', message: 'save failed', recordId: 42, code: 'E_FIXTURE' });
  expect(info).toMatchObject({ level: 'info', message: 'job done', recordId: 43 });
});
