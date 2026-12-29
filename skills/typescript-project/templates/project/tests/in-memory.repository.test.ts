import { describe, expect, it } from 'bun:test';
import { InMemoryExampleRepository } from '../src/adapters/in-memory.repository.js';

const stamp = '2025-01-02T03:04:05.000Z';
const fixture = () => ({ id: 'one', name: 'First', createdAt: new Date(stamp) });

describe('in-memory repository snapshots', () => {
  it('preserves the stored identity after the input is edited', async () => {
    const repo = new InMemoryExampleRepository();
    const input = fixture();
    await repo.save(input);
    input.id = 'changed';
    input.createdAt.setTime(0);
    expect(await repo.findById('one')).toEqual(fixture());
    expect(await repo.findById('changed')).toBeNull();
  });

  it('does not write through the value returned by save', async () => {
    const repo = new InMemoryExampleRepository();
    const saved = await repo.save(fixture());
    saved.name = '';
    expect((await repo.findById('one'))?.name).toBe('First');
  });

  it('does not write through an individual read or its Date', async () => {
    const repo = new InMemoryExampleRepository();
    await repo.save(fixture());
    const row = await repo.findById('one');
    if (!row) throw new Error('expected saved row');
    row.createdAt.setTime(0);
    row.name = 'Updated';
    expect(await repo.findById('one')).toEqual(fixture());
    await repo.save(row);
    expect(await repo.findById('one')).toEqual(row);
  });

  it('does not write through list members', async () => {
    const repo = new InMemoryExampleRepository();
    await repo.save(fixture());
    await repo.save({ ...fixture(), id: 'two' });
    const [first] = await repo.findAll();
    if (!first) throw new Error('expected list member');
    first.id = 'two';
    first.createdAt.setTime(0);
    expect((await repo.findAll()).map((entry) => entry.id)).toEqual(['one', 'two']);
    expect(await repo.findById('one')).toEqual(fixture());
  });

  it('keeps replace, delete, clear, and missing reads unchanged', async () => {
    const repo = new InMemoryExampleRepository();
    await repo.save(fixture());
    await repo.save({ ...fixture(), name: 'Replacement' });
    expect(repo.size()).toBe(1);
    expect((await repo.findById('one'))?.name).toBe('Replacement');
    await repo.delete('one');
    expect(await repo.findById('one')).toBeNull();
    await repo.save(fixture());
    repo.clear();
    expect(await repo.findAll()).toEqual([]);
  });
});
