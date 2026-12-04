// Aggregate uploaded corrections into what the site reads.
//
// Every correction is its own timestamped file in bundle/corrections/ — one per upload, append-only, so
// two machines never write the same file and a change never rewrites somebody else's. At build time this
// folds them, newest first: for the same model.base (or the same publisher spelling) the most recent
// fragment wins, everything else accumulates.
//
// It writes two things:
//   bundle/corrections.json     the list the legacy page reads
//   bundle/registry/models.json  the same fixes as registry aliases, which is what site-data resolves
//                                 identity from when registry/ is in the bundle
//
//   node scripts/merge-corrections.mjs [--bundle DIR] [--check]
//
// --check validates the fragments and writes nothing (exit 1 on any problem).

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const arg = (name, fallback) => {
  const i = process.argv.indexOf(name);
  return i === -1 ? fallback : process.argv[i + 1];
};
const bundle = path.resolve(arg('--bundle', path.join(root, 'bundle')));
const checkOnly = process.argv.includes('--check');

const readJson = (p) => JSON.parse(fs.readFileSync(p, 'utf8'));
const writeJson = (p, v) => {
  fs.mkdirSync(path.dirname(p), { recursive: true });
  fs.writeFileSync(p, JSON.stringify(v, null, 1) + '\n');
};

const problems = [];
const dir = path.join(bundle, 'corrections');

// ---- fragments, oldest first so a later one overwrites an earlier one ----
const fragments = fs.existsSync(dir)
  ? fs
      .readdirSync(dir)
      .filter((f) => f.endsWith('.json'))
      .sort()
      .map((name) => {
        const file = path.join(dir, name);
        let data;
        try {
          data = readJson(file);
        } catch {
          problems.push(`${name}: not valid JSON`);
          return null;
        }
        if (data.record !== 'correction') problems.push(`${name}: record must be "correction"`);
        if (data.format_version !== 1) problems.push(`${name}: format_version must be 1`);
        if (typeof data.at !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(data.at))
          problems.push(`${name}: missing "at" (the timestamp that decides what wins)`);
        for (const m of data.models || []) {
          for (const key of ['base', 'to_base', 'maker', 'reason'])
            if (!m[key]) problems.push(`${name}: model ${m.base || '?'}: missing "${key}"`);
          if (m.to_base && m.maker && !m.to_base.startsWith(m.maker + '/'))
            problems.push(`${name}: model ${m.base}: maker "${m.maker}" isn't the start of "${m.to_base}"`);
        }
        for (const p of data.publishers || []) {
          if (!p.from || !p.to) problems.push(`${name}: publisher entry needs "from" and "to"`);
        }
        return { ...data, name };
      })
      .filter(Boolean)
      .sort((a, b) =>
        a.at === b.at
          ? path.parse(a.name).name.localeCompare(path.parse(b.name).name, 'en', { numeric: true })
          : String(a.at ?? '').localeCompare(String(b.at ?? '')),
      )
  : [];

// ---- fold: latest wins per base / per recorded spelling ----
const models = new Map();
const publishers = new Map();
for (const f of fragments) {
  for (const m of f.models || []) models.set(m.base, m);
  for (const p of f.publishers || []) publishers.set(p.from, p);
}

const corrections = {
  record: 'corrections',
  format_version: 3,
  models: [...models.values()]
    .sort((a, b) => a.base.localeCompare(b.base))
    .map(({ base, to_base, maker, publisher, reason }) => ({
      base,
      to_base,
      maker,
      ...(publisher ? { publisher } : {}),
      reason,
    })),
  publishers: [...publishers.values()]
    .sort((a, b) => a.from.localeCompare(b.from))
    .map(({ from: recorded, to }) => ({ from: recorded, to })),
};

// ---- the same fixes as registry aliases ----
const modelsPath = path.join(bundle, 'registry', 'models.json');
const registry = readJson(path.join(bundle, 'registry', 'models.base.json'));
for (const model of registry.models) {
  if (model.aliases) model.aliases = model.aliases.filter((alias) => !models.has(alias.base));
}
const byId = new Map(registry.models.map((m) => [m.id, m]));
// A correction's to_base may differ from the registry id only by case (legacy spellings keep capitals).
// Matching case-insensitively stops one model appearing twice under two casings.
const idByLower = new Map(registry.models.map((m) => [m.id.toLowerCase(), m.id]));
const added = [];
for (const [base, c] of [...models.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
  const targetId = idByLower.get(c.to_base.toLowerCase()) || c.to_base;
  let model = byId.get(targetId);
  if (!model) {
    model = { id: targetId, maker: c.maker, aliases: [] };
    registry.models.push(model);
    byId.set(targetId, model);
    idByLower.set(targetId.toLowerCase(), targetId);
    added.push(`model ${targetId}`);
  }
  const aliases = (model.aliases ||= []);
  const alias = aliases.find((a) => a.base === base);
  const corrected = { base, reason: c.reason, ...(c.publisher ? { packager: c.publisher } : {}) };
  if (!alias) {
    aliases.push(corrected);
    added.push(`alias ${base} -> ${targetId}`);
  } else if (alias.reason !== c.reason || alias.packager !== c.publisher) {
    aliases[aliases.indexOf(alias)] = corrected;
    added.push(`alias ${base} -> ${targetId} (updated)`);
  }
}
registry.models.sort((a, b) => a.id.localeCompare(b.id));

if (problems.length) {
  console.error(`corrections: ${problems.length} problem(s)`);
  for (const p of problems.slice(0, 20)) console.error('  ' + p);
  process.exit(1);
}

const correctionsPath = path.join(bundle, 'corrections.json');
const before = fs.existsSync(correctionsPath) ? fs.readFileSync(correctionsPath, 'utf8') : '';
const modelsBefore = fs.existsSync(modelsPath) ? fs.readFileSync(modelsPath, 'utf8') : '';
const changedCorrections = before !== JSON.stringify(corrections, null, 1) + '\n';
const changedModels = modelsBefore !== JSON.stringify(registry, null, 1) + '\n';

if (!checkOnly) {
  if (changedCorrections) writeJson(correctionsPath, corrections);
  if (changedModels) writeJson(modelsPath, registry);
}
console.log(
  `corrections: ${fragments.length} fragments -> ${corrections.models.length} models, ${corrections.publishers.length} publisher spellings` +
    (checkOnly
      ? ' (check only, nothing written)'
      : `; ${changedCorrections ? 'corrections.json updated' : 'corrections.json unchanged'}, ` +
        `${changedModels ? `registry/models.json updated (${added.length} changes)` : 'registry/models.json unchanged'}`),
);
