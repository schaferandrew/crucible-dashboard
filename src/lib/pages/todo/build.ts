// The todo page's entries for one section of one suite: the candidate setups (TODO-DATA-01), the tasks each
// still lacks, and the sections the page offers (TODO-CTRL-02, TODO-URL-04). Pure over a loaded `SuiteIndex`.

import { suiteInfo } from '$lib/core/catalog';
import {
  cellsOf,
  buildRows,
  rowLabel,
  sectionView,
  viewFor,
  type Candidate,
  type RowStats,
  type View,
} from '$lib/core/scoring';
import { facetLabel, facetValue } from '$lib/core/scope';
import { COMBINED, type SetupId, type SuiteIndex } from '$lib/core/types';
import { computeLeft, type Entry, type Left, type TaskLite, type TaskTimes } from './shape';

export interface SectionChoice {
  id: string;
  label: string;
}

/** Sections with scored tasks, with Combined first when it spans multiple scored sections. */
export function sectionChoices(index: SuiteIndex): SectionChoice[] {
  const info = suiteInfo(index.catalog);
  const withTasks = info.modes.filter((m) => sectionView(index, m.id).activeCount > 0);
  const choices: SectionChoice[] = (withTasks.length ? withTasks : info.modes).map((m) => ({
    id: m.id,
    label: m.label || cap(m.id),
  }));
  if (info.hasCombined && withTasks.length > 1) choices.unshift({ id: COMBINED, label: info.combinedLabel });
  return choices;
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** The section to show: the requested one if the suite offers it, else the first (TODO-URL-04). */
export function pickSection(
  choices: readonly SectionChoice[],
  requested: string | null,
): SectionChoice | null {
  return choices.find((c) => c.id === requested) ?? choices[0] ?? null;
}

/** The section's scored tasks in display order, with their tier labels. */
function sectionTasks(view: View): TaskLite[] {
  return view.tasks
    .filter((t) => t.status === 'active')
    .map((t) => ({
      id: t.id,
      name: t.name || t.id,
      tier: t.tier ? view.info.tier(t.tier).label : null,
    }));
}

export interface RunTarget {
  source: SetupId;
  reasoning: string;
  harnesses: readonly string[];
}

export interface TodoStats extends RowStats {
  targets: ReadonlyMap<string, RunTarget>;
}

export interface TodoBuild {
  view: View;
  tasks: TaskLite[];
  /** Candidates considered. */
  considered: number;
  /** Candidates with a counted mean for every scored task (summarised, not listed). */
  complete: number;
  entries: Entry<TodoStats>[];
}

export function hardwareChoices(index: SuiteIndex, section: string): SectionChoice[] {
  const options = new Map<string, string>();
  for (const { first } of viewFor(index, section).candidates()) {
    const id = facetValue(first, 'hw');
    if (id && !options.has(id)) options.set(id, facetLabel(index, 'hw', id, first));
  }
  return [...options].map(([id, label]) => ({ id, label })).sort((a, b) => a.label.localeCompare(b.label));
}

/** A candidate is listed only when it has at least one scored task left. */
export function buildTodo(
  index: SuiteIndex,
  section: string,
  all: boolean,
  times: TaskTimes,
  hardware: string | null = null,
): TodoBuild {
  const view = viewFor(index, section);
  const partTasks = view.parts.map(sectionTasks);
  const tasks = partTasks.flat();
  const matches = ({ first }: Candidate) => !hardware || facetValue(first, 'hw') === hardware;
  const stats: RowStats[] = all
    ? view
        .candidates()
        .filter(matches)
        .map((c) => view.stats(c))
        .filter((s) => s.runs > 0)
    : buildRows(index, view, matches);
  const entries: Entry<TodoStats>[] = [];
  for (const s of stats) {
    const remaining: Left[] = [];
    const targets = new Map<string, RunTarget>();
    view.parts.forEach((part, i) => {
      const member = s.candidate.members[i];
      const left = computeLeft(
        member?.id ?? '',
        partTasks[i]!,
        member ? cellsOf(index, member.id) : new Map(),
        times,
      );
      if (!left) return;
      remaining.push(left);
      const target = {
        source: member?.id ?? s.setup.id,
        reasoning: member?.reasoning ?? s.setup.reasoning,
        harnesses: member ? [member.harness] : part.harnesses,
      };
      for (const task of left.tasks) targets.set(task.task.id, target);
    });
    if (!remaining.length) continue;
    const sum = (key: Exclude<keyof Left, 'tasks'>) =>
      remaining.reduce((total, part) => total + part[key], 0);
    entries.push({
      key: s.candidate.id,
      label: rowLabel(index, s.candidate.model, s.candidate.reasoning),
      score: s.overall.score,
      left: {
        tasks: remaining.flatMap((part) => part.tasks),
        toRun: sum('toRun'),
        failed: sum('failed'),
        awaiting: sum('awaiting'),
        est: sum('est'),
        unknown: sum('unknown'),
        effort: sum('effort'),
      },
      stat: { ...s, targets },
    });
  }
  return { view, tasks, considered: stats.length, complete: stats.length - entries.length, entries };
}
