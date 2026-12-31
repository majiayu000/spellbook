import { expect, test } from 'bun:test';
import { spawnSync } from 'node:child_process';

const loggerUrl = new URL('../src/lib/logger.ts', import.meta.url).href;

function runLogger(script: string) {
  return spawnSync(process.execPath, ['--eval', `
    import { createLogger } from ${JSON.stringify(loggerUrl)};
    ${script}
  `], {
    env: { NODE_ENV: 'development', LOG_LEVEL: 'info' },
    encoding: 'utf8',
  });
}

function details(line: string, prefix: string) {
  const timeEnd = line.indexOf('] ');
  expect(timeEnd).toBeGreaterThan(0);
  expect(new Date(line.slice(1, timeEnd)).toISOString()).toBe(line.slice(1, timeEnd));
  const event = line.slice(timeEnd + 2);
  expect(event.startsWith(prefix + ' ')).toBe(true);
  return JSON.parse(event.slice(prefix.length + 1));
}

test('development events preserve nested child context and per-call overrides', () => {
  const run = runLogger(`
    const parent = createLogger('fixture').child({ batch: 1 });
    const child = parent.child({ item: 2 });
    child.info('started');
    child.info('updated', { item: 3, extra: true });
    child.info('finished');
    parent.info('parent');
    child.debug('filtered');
  `);
  expect(run.status).toBe(0);
  expect(run.stderr).toBe('');
  const lines = run.stdout.trim().split('\n');
  expect(lines).toHaveLength(4);
  expect(details(lines[0]!, 'INFO  started')).toEqual({ module: 'fixture', batch: 1, item: 2 });
  expect(details(lines[1]!, 'INFO  updated')).toEqual({
    module: 'fixture', batch: 1, item: 3, extra: true,
  });
  expect(details(lines[2]!, 'INFO  finished')).toEqual({ module: 'fixture', batch: 1, item: 2 });
  expect(details(lines[3]!, 'INFO  parent')).toEqual({ module: 'fixture', batch: 1 });
});

test('development details do not contradict the authoritative event identity', () => {
  const run = runLogger(`
    const log = createLogger('fixture').child({ service: 'other', level: 'debug' });
    log.error('failed', { timestamp: null, message: 'alternate', item: 1 });
  `);
  expect(run.status).toBe(0);
  expect(run.stdout).toBe('');
  expect(details(run.stderr.trim(), 'ERROR failed')).toEqual({ module: 'fixture', item: 1 });
});
