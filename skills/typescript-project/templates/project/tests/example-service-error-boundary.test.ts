import { expect, test } from 'bun:test';
import { z } from 'zod';
import { InMemoryExampleRepository } from '../src/adapters/in-memory.repository.js';
import { ExampleService, type Example } from '../src/services/example.service.js';

class FailingRepository extends InMemoryExampleRepository {
  attempts = 0;

  constructor(private readonly failure: Error) {
    super();
  }

  override async save(): Promise<Example> {
    this.attempts += 1;
    throw this.failure;
  }
}

function persistenceValidationError(): z.ZodError {
  const result = z.object({ storedRevision: z.number() }).safeParse({
    storedRevision: 'invalid persistence fixture',
  });
  if (result.success) throw new Error('invalid persistence fixture unexpectedly passed');
  return result.error;
}

test('invalid caller input produces the validation result without saving', async () => {
  const repo = new FailingRepository(persistenceValidationError());
  const service = new ExampleService(repo);

  const result = await service.create({ name: '' });
  expect(result.ok).toBe(false);
  if (result.ok) throw new Error('expected input validation failure');
  expect(result.error).toMatchObject({
    code: 'VALIDATION_ERROR',
    message: 'Invalid input',
    statusCode: 400,
  });
  expect(repo.attempts).toBe(0);
});

test('a repository ZodError is not attributed to valid caller input', async () => {
  const failure = persistenceValidationError();
  const repo = new FailingRepository(failure);
  const service = new ExampleService(repo);

  await expect(service.create({ name: 'Valid input' })).rejects.toBe(failure);
  expect(repo.attempts).toBe(1);
});

test('other repository errors still propagate unchanged', async () => {
  const failure = new Error('synthetic repository failure');
  const repo = new FailingRepository(failure);
  const service = new ExampleService(repo);

  await expect(service.create({ name: 'Valid input' })).rejects.toBe(failure);
  expect(repo.attempts).toBe(1);
});
