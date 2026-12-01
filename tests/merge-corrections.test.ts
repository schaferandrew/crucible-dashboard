import { execFileSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect, test } from 'vitest';

test('rebuilds aliases from reviewed models and preserves publisher spellings', () => {
  const bundle = mkdtempSync(join(tmpdir(), 'crucible-corrections-'));
  const write = (file: string, data: unknown) => writeFileSync(join(bundle, file), JSON.stringify(data));
  const read = (file: string) => JSON.parse(readFileSync(join(bundle, file), 'utf8'));
  const build = () => execFileSync(process.execPath, ['scripts/merge-corrections.mjs', '--bundle', bundle]);
  const fragment = (suffix: string, target: string) =>
    write(`corrections/20261201T060000Z-source${suffix}.json`, {
      record: 'correction',
      format_version: 1,
      at: '2026-12-01T06:00:00Z',
      models: [{ base: 'source', to_base: target, maker: 'qwen', reason: target }],
      publishers: [{ from: 'Qwen', to: 'qwen' }],
    });

  try {
    mkdirSync(join(bundle, 'registry'));
    mkdirSync(join(bundle, 'corrections'));
    write('registry/models.base.json', {
      models: [
        { id: 'qwen/First', maker: 'qwen', aliases: [{ base: 'source' }] },
        { id: 'qwen/Latest', maker: 'qwen' },
      ],
    });
    fragment('', 'qwen/first');
    build();
    fragment('-2', 'qwen/intermediate');
    fragment('-10', 'qwen/latest');
    build();
    const registry = read('registry/models.json');
    expect(registry.models).toEqual([
      { id: 'qwen/First', maker: 'qwen', aliases: [] },
      {
        id: 'qwen/Latest',
        maker: 'qwen',
        aliases: [{ base: 'source', reason: 'qwen/latest' }],
      },
    ]);
    expect(read('corrections.json').publishers).toEqual([{ from: 'Qwen', to: 'qwen' }]);
    build();
    expect(read('registry/models.json')).toEqual(registry);
  } finally {
    rmSync(bundle, { recursive: true, force: true });
  }
});
