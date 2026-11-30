<script lang="ts">
  import { afterNavigate } from '$app/navigation';
  import { onMount, untrack } from 'svelte';
  import { SvelteSet } from 'svelte/reactivity';
  import type { RowStats } from '$lib/core/scoring';
  import type { SuiteId } from '$lib/core/types';
  import { modelHref, suiteParam, taskHref } from '$lib/paths';
  import { setupLabel } from '$lib/labels';
  import TierCell from '$lib/ui/tables/TierCell.svelte';
  import { buildTodo } from '$lib/pages/todo/build';
  import ModelRef from '$lib/pages/todo/ModelRef.svelte';
  import {
    catalogTimes,
    countsLine,
    estimateText,
    plural,
    recommend,
    SORT_KEYS,
    SORT_LABELS,
    sortEntries,
    type Entry,
    type SortKey,
  } from '$lib/pages/todo/shape';
  import { TodoState } from '$lib/pages/todo/state.svelte';
  import RunScript from '$lib/pages/todo/RunScript.svelte';
  import TaskList from '$lib/pages/todo/TaskList.svelte';
  import CoverageBar from '$lib/ui/tables/CoverageBar.svelte';
  import Empty from '$lib/ui/feedback/Empty.svelte';
  import ErrorBoundary from '$lib/ui/feedback/ErrorBoundary.svelte';
  import Loading from '$lib/ui/feedback/Loading.svelte';
  import PageHeader from '$lib/ui/layout/PageHeader.svelte';
  import ResponsiveTable from '$lib/ui/tables/ResponsiveTable.svelte';
  import SectionRadiogroup from '$lib/ui/controls/SectionRadiogroup.svelte';
  import SelectField from '$lib/ui/controls/SelectField.svelte';
  import SuiteNotes from '$lib/ui/controls/SuiteNotes.svelte';
  import SuiteSelect from '$lib/ui/controls/SuiteSelect.svelte';
  import type { Column } from '$lib/ui/tables/table';

  import type { PageData } from '../../../routes/todo/$types';

  let { data }: { data: PageData } = $props();

  const st = untrack(() => new TodoState(data.meta, data.index));
  onMount(() => st.init());
  afterNavigate(({ type }) => {
    if (type !== 'enter') void st.syncFromUrl();
  });

  const section = $derived(st.section);
  const suiteQ = $derived(suiteParam(st.suite, data.meta.current_suite));
  const info = $derived(st.index.catalog);

  // Estimates come from the catalog's per-task typical times and setup_stats: nothing else to fetch
  const times = $derived(catalogTimes(st.index.catalog.tasks, st.index));
  const built = $derived(section ? buildTodo(st.index, section.id, st.all, times, st.hardware) : null);
  const sorted = $derived(built ? sortEntries(built.entries, st.sort) : []);
  const pick = $derived(built ? recommend(built.entries) : null);
  const view = $derived(built?.view ?? null);
  const aggMax = $derived(view ? view.aggMax() : 10);
  const overallLabel = $derived(view?.info.overallLabel ?? 'Overall');
  const sub = $derived(
    built ? countsLine(built.entries.length, st.all, built.tasks.length, built.complete) : '',
  );

  const empty = $derived(
    st.hardware && !built?.considered
      ? 'No setups match this hardware.'
      : 'Every setup here has a counted run of every scored task. Nothing left to run.',
  );

  const columns: Column<Entry<RowStats>>[] = $derived([
    { id: 'setup', header: 'Setup', rowHeader: true },
    { id: 'done', header: 'Done', cardHide: true },
    { id: 'left', header: 'Left', align: 'end', cardHide: true },
    { id: 'est', header: 'Estimated', align: 'end', cardHide: true },
    { id: 'overall', header: `${overallLabel} so far`, cardLabel: `${overallLabel} so far` },
    { id: 'tasks', header: 'Tasks left', cardHide: true },
    { id: 'summary', header: 'Progress', tableHide: true, cardLabel: false },
    { id: 'cardtasks', header: 'Tasks left', tableHide: true, cardLabel: false },
  ]);

  const hardwareOptions = $derived([{ id: '', label: 'All hardware' }, ...st.hardwareOptions]);
  const sortOptions = SORT_KEYS.map((id) => ({ id, label: SORT_LABELS[id] }));

  const expandedScripts = new SvelteSet<string>();
  const scriptId = (entry: Entry<RowStats>) =>
    `todo-script-${encodeURIComponent(JSON.stringify([st.suite, section?.id, entry.key]))}`;

  function toggleScript(id: string) {
    if (expandedScripts.has(id)) expandedScripts.delete(id);
    else expandedScripts.add(id);
  }
</script>

{#snippet scriptToggle(entry: Entry<RowStats>)}
  {#if entry.left.toRun}
    {@const id = scriptId(entry)}
    {@const expanded = expandedScripts.has(id)}
    <button
      type="button"
      class="script-toggle"
      aria-label="Crucible script for {entry.label}"
      aria-expanded={expanded}
      aria-controls={expanded ? id : undefined}
      onclick={() => toggleScript(id)}
    >
      <svg aria-hidden="true" focusable="false" width="12" height="12" viewBox="0 0 12 12">
        <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" stroke-width="1.5" />
      </svg>
      Crucible script
    </button>
  {/if}
{/snippet}

<PageHeader title="What to run next" crumbs={[{ label: 'What to run next' }]}>
  The setups and tasks that would most improve the leaderboard: which scored tasks each setup has no counted
  result for yet, and what finishing them would take.
</PageHeader>

{#if st.failure}<p class="banner bad" role="alert">{st.failure}</p>{/if}

<div class="filters">
  {#if data.meta.suites.length > 1}
    <div class="suite-filter">
      <SuiteSelect meta={data.meta} value={st.suite} onchange={(suite: SuiteId) => st.setSuite(suite)} />
    </div>
  {/if}

  {#if st.choices.length > 1}
    <SectionRadiogroup
      id="todo-mode"
      choices={st.choices}
      value={section?.id}
      onselect={(id) => st.setMode(id)}
    />
  {/if}

  {#if st.hardwareOptions.length}
    <div class="hardware-filter">
      <SelectField
        id="todo-hardware"
        label="Hardware"
        options={hardwareOptions}
        value={st.hardware ?? ''}
        onchange={(value) => st.setHardware(value || null)}
      />
    </div>
  {/if}
</div>
<SuiteNotes index={st.index} meta={data.meta} unknown={st.unknownSuite} />

<section aria-label="Remaining tasks" class:loading={st.loading} aria-busy={st.loading}>
  {#if !section}
    <Empty>{info.suite.name} has no sections with scored tasks yet.</Empty>
  {:else if !built}
    <Loading label="Working out what's left…" />
  {:else}
    <h2>Recommended next</h2>
    <ErrorBoundary what="the recommendation">
      {#if !pick}
        <Empty>{empty}</Empty>
      {:else}
        {@const e = pick.entry}
        <div class="card pick">
          <div class="ctitle"><ModelRef stat={e.stat} label={e.label} suite={suiteQ} /></div>
          <p class="setup muted">{setupLabel(e.stat)}</p>
          <p class="why">
            {plural(e.left.toRun, 'task')} to run · {e.stat.progress.done}/{e.stat.progress.total} done{e.left
              .awaiting
              ? ' · ' + plural(e.left.awaiting, 'run') + ' awaiting a score'
              : ''}{e.left.toRun ? ' · ' + estimateText(e.left) + ' estimated' : ''}
          </p>
          {#if pick.order.length}
            <p class="muted">Run these, quickest and never-failed first:</p>
            <TaskList items={pick.order} suite={suiteQ} />
            {#key JSON.stringify([st.suite, section.id, e.key])}
              <RunScript suite={st.suite} setup={e.stat.setup} tasks={pick.order} />
            {/key}
          {/if}
          {#if pick.then.length}
            <p class="muted">
              Then:
              {#each pick.then as x, i (x.key)}{i ? ', ' : ''}<a
                  href={modelHref(x.stat.candidate.model, suiteQ)}>{x.label}</a
                >
                ({plural(x.left.toRun, 'task')}){/each}
            </p>
          {/if}
          <p class="foot muted">
            Easiest means fewest tasks to run, each task this setup already timed out or errored on counting
            extra, then the least estimated time: each task's median finished time across setups, scaled by
            this setup's own pace.
          </p>
        </div>
      {/if}
    </ErrorBoundary>

    <h2>Setups with tasks left</h2>
    <div class="controls">
      <SelectField
        id="todo-sort"
        label="Sort by"
        options={sortOptions}
        value={st.sort}
        onchange={(value: SortKey) => st.setSort(value)}
      />
      <label class="check">
        <input type="checkbox" checked={st.all} onchange={(e) => st.setAll(e.currentTarget.checked)} />
        Every setup, not just each model's best
      </label>
    </div>
    {#if sub}<p class="muted sub">{sub}</p>{/if}

    <ErrorBoundary what="the setups with tasks left">
      <ResponsiveTable
        rows={sorted}
        {columns}
        rowKey={(e) => e.key}
        caption="Setups with tasks left, {section.label}, {info.suite.name}"
        {empty}
        rowExpanded={(entry) => entry.left.toRun > 0 && expandedScripts.has(scriptId(entry))}
      >
        {#snippet rowDetails(entry)}
          {@const id = scriptId(entry)}
          {#key id}
            <div {id} class="script-details">
              <RunScript
                suite={st.suite}
                setup={entry.stat.setup}
                tasks={entry.left.tasks}
                disclosure={false}
              />
            </div>
          {/key}
        {/snippet}
        {#snippet cell(e, col)}
          {#if col.id === 'setup'}
            <ModelRef stat={e.stat} label={e.label} suite={suiteQ} />
            <div class="setup muted">{setupLabel(e.stat)}</div>
          {:else if col.id === 'done'}
            <CoverageBar
              done={e.stat.progress.done}
              total={e.stat.progress.total}
              share={e.stat.progress.share}
              local={e.stat.local}
            />
            {#if e.stat.inProgress}<span class="tag warn">in progress</span>{/if}
          {:else if col.id === 'left'}
            {e.left.tasks.length}{e.left.failed ? ` (${e.left.failed} failed)` : ''}
          {:else if col.id === 'est'}
            {estimateText(e.left)}
          {:else if col.id === 'overall'}
            <TierCell
              result={e.stat.overall}
              max={aggMax}
              local={e.stat.local}
              label={overallLabel}
              coverageMin={built.view.info.coverageMin}
            />
          {:else if col.id === 'tasks'}
            <span class="names">
              {#each e.left.tasks as x, i (x.task.id)}{i ? ', ' : ''}<a
                  href={taskHref(x.task.id, suiteQ)}
                  title="{x.task.tier ? x.task.tier + ' · ' : ''}{x.why}">{x.task.name}</a
                >{/each}
            </span>
            {@render scriptToggle(e)}
          {:else if col.id === 'summary'}
            {e.stat.progress.done}/{e.stat.progress.total} done · {e.left.tasks.length} left · {estimateText(
              e.left,
            )}
          {:else if col.id === 'cardtasks'}
            <TaskList items={e.left.tasks} limit={4} suite={suiteQ} />
            {@render scriptToggle(e)}
          {/if}
        {/snippet}
      </ResponsiveTable>
    </ErrorBoundary>
  {/if}
</section>

<style>
  h2 {
    margin-top: var(--space-5);
  }
  section.loading {
    opacity: 0.6;
  }
  .filters {
    --field-control-height: 2.5rem;
    display: flex;
    flex-wrap: wrap;
    align-items: start;
    gap: var(--space-4);
    max-width: 47.5rem;
  }
  .suite-filter {
    flex: 1 1 10rem;
    min-width: 0;
  }
  .hardware-filter {
    flex: 1.55 1 13rem;
    min-width: 0;
  }
  @media (max-width: 639px) {
    .filters {
      --field-control-height: 2.75rem;
      --select-font-size: var(--text-md);
      --segment-justify: stretch;
      --segment-flex: 1 1 0;
      --segment-block-padding: 0;
      display: grid;
      grid-template-columns: minmax(0, 1fr);
      gap: var(--space-3);
    }
  }
  .controls {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3) var(--space-5);
    align-items: end;
    margin-bottom: var(--space-3);
  }
  .check {
    display: flex;
    gap: var(--space-2);
    align-items: center;
    min-height: 2.5rem;
    font-size: var(--text-sm);
  }
  .sub {
    margin: 0 0 var(--space-3);
    font-size: var(--text-sm);
  }
  .card.pick {
    max-width: 60rem;
    padding: var(--space-4);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    background: var(--surface);
  }
  .ctitle {
    font-size: var(--text-md);
  }
  .card p {
    margin: var(--space-2) 0 0;
  }
  .setup {
    font-size: var(--text-sm);
  }
  .foot {
    font-size: var(--text-sm);
  }
  .names {
    overflow-wrap: anywhere;
  }
  .script-toggle {
    display: flex;
    align-items: center;
    gap: var(--space-1);
    min-height: 1.75rem;
    margin-top: var(--space-1);
    padding: 0;
    border: 0;
    background: transparent;
    color: var(--accent);
    text-align: start;
  }
  .script-toggle svg {
    flex: none;
  }
  .script-toggle[aria-expanded='true'] svg {
    transform: rotate(180deg);
  }
  .script-toggle:hover {
    text-decoration: underline;
  }
  .script-details {
    display: flow-root;
  }
  .script-details :global(p) {
    margin: var(--space-2) 0;
  }
  @media (pointer: coarse) {
    .script-toggle {
      min-height: 44px;
    }
  }
</style>
