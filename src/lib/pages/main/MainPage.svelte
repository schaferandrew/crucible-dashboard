<script lang="ts">
  import { afterNavigate } from '$app/navigation';
  import { onMount, untrack } from 'svelte';
  import { DIMS_LEADERBOARD } from '$lib/pages/main/dims';
  import { scope } from '$lib/core/scope';
  import { OVERALL, type SortSpec } from '$lib/core/scoring';

  import { link, suiteParam, taskHref } from '$lib/paths';
  import Bars from '$lib/pages/main/Bars.svelte';
  import CompareTray from '$lib/pages/main/CompareTray.svelte';
  import Heatmap from '$lib/pages/main/Heatmap.svelte';
  import Leaderboard from '$lib/pages/main/Leaderboard.svelte';
  import Matrix from '$lib/pages/main/Matrix.svelte';
  import MoreModels from '$lib/pages/main/MoreModels.svelte';
  import { caveat, caveatText, footnote, leaderboardNote } from '$lib/pages/main/phrases';
  import { Picks } from '$lib/pages/main/picks.svelte';
  import Scatter from '$lib/pages/main/Scatter.svelte';
  import { takeaways } from '$lib/pages/main/takeaways';
  import Takeaways from '$lib/pages/main/Takeaways.svelte';
  import { ContextState } from '$lib/ui/controls/contextState.svelte';
  import ControlPanel from '$lib/ui/controls/ControlPanel.svelte';
  import ErrorBoundary from '$lib/ui/feedback/ErrorBoundary.svelte';
  import PageHeader from '$lib/ui/layout/PageHeader.svelte';

  import type { PageData } from '../../../routes/$types';

  let { data }: { data: PageData } = $props();

  // The default view (Combined, no filters) is what gets prerendered; the URL is read on mount.
  const cs = untrack(() => new ContextState({ meta: data.meta, index: data.index }));
  const picks = new Picks();
  let showInProgress = $state(false);
  let sort = $state.raw<SortSpec>({ key: OVERALL, dir: -1 });
  let filtersOpen = $state(false);
  let filtersTop = $state<HTMLDivElement>();

  // A sort key the section doesn't have falls back to Overall
  const effectiveSort = $derived.by<SortSpec>(() => {
    const view = scope(cs.index, cs.ctx).view;
    const ok =
      sort.key === 'model' ||
      sort.key === 'time' ||
      sort.key === 'tps' ||
      sort.key === 'cost' ||
      (sort.key === OVERALL && view.showAgg) ||
      view.tiers.some((t) => t.id === sort.key);
    return ok ? sort : { key: OVERALL, dir: -1 };
  });

  const sc = $derived(scope(cs.index, cs.ctx, { showInProgress, sort: effectiveSort }));
  const filterState = $derived({ ctx: cs.ctx, showInProgress });
  const scoredRows = $derived(sc.visible.filter((row) => row.ran));
  // The takeaways read counted scores only: never the provisional preview
  const counted = $derived(cs.ctx.provisional ? scope(cs.index, { ...cs.ctx, provisional: false }) : sc);
  const suiteQ = $derived(suiteParam(cs.ctx.suite, data.meta.current_suite));
  const info = $derived(sc.view.info);
  const cav = $derived(caveatText(caveat(cs.index), cs.index.catalog.suite.name));
  const combined = $derived(sc.view.kind === 'combined');

  function onsort(key: string) {
    const natural = key === 'time' || key === 'cost' || key === 'model' ? 1 : -1;
    sort = effectiveSort.key === key ? { key, dir: -effectiveSort.dir as 1 | -1 } : { key, dir: natural };
  }

  function goToFilters() {
    filtersOpen = true;
    filtersTop?.scrollIntoView({ block: 'start' });
    filtersTop?.focus({ preventScroll: true });
  }

  function filterModel(model: string) {
    void cs.update({ ...cs.ctx, filters: { ...cs.ctx.filters, model: new Set([model]) } });
    goToFilters();
  }

  onMount(() => {
    picks.load();
    void cs.init();
  });
  afterNavigate(({ type }) => {
    if (type !== 'enter') void cs.syncFromUrl();
  });
</script>

<PageHeader title="Crucible" docTitle="Leaderboard" breadcrumbs={false}>
  <p>
    Crucible is an AI task gauntlet to analyze whether local models are capable of real work. Can they write
    code for personal projects? Keep working when the internet is unavailable? Accomplish tasks involving
    personal data we don't want to share with cloud providers for training? The tasks are divided into
    sections and sorted into tiers of difficulty. Play around, I think you'll be surprised by the performance
    of these small models.
  </p>
  <p class="muted">
    Everything below was created and written by or with the help of AI.
    <a href={link('/about/')}>How Crucible works, and how to run it yourself &rarr;</a>
  </p>
</PageHeader>

{#if cs.failure}<p class="banner bad" role="alert">{cs.failure}</p>{/if}

<div bind:this={filtersTop} class="filters-top" tabindex="-1" role="group" aria-label="Leaderboard filters">
  <ControlPanel
    index={cs.index}
    meta={data.meta}
    ctx={cs.ctx}
    onctx={cs.update}
    {sc}
    dims={DIMS_LEADERBOARD}
    {showInProgress}
    onprogress={(show) => (showInProgress = show)}
    unknownSuite={cs.unknownSuite}
    showAttemptScoring
    label="Leaderboard controls"
    bind:open={filtersOpen}
  />
</div>

<div class="results" class:loading={cs.loading} aria-busy={cs.loading}>
  <ErrorBoundary what="the takeaways">
    <Takeaways lines={takeaways(cs.index, counted)} suite={suiteQ} />
  </ErrorBoundary>

  <h2>Leaderboard</h2>
  <p class="note muted">{leaderboardNote(sc).join(' ')}</p>
  {#if info.tiebreakTask && sc.view.parts.some((part) => part.id === info.tiebreakTask?.mode)}
    <p class="note muted">
      <a href={taskHref(info.tiebreakTask.id, suiteQ)}>The image task</a> breaks exact {info.overallLabel}
      ties between setups with image scores. It does not affect the average or coverage.
    </p>
  {/if}

  <ErrorBoundary what="the chart">
    <Bars
      rows={sc.visible}
      yMax={sc.view.aggMax(sc.ctx.exclude)}
      label={sc.view.showAgg ? info.overallLabel : (sc.view.tiers[0]?.label ?? info.overallLabel)}
      coverageMin={info.coverageMin}
      suite={suiteQ}
      onfilter={filterModel}
    />
  </ErrorBoundary>

  <ErrorBoundary what="the leaderboard">
    <MoreModels rows={sc.visible} {filterState} onfilters={goToFilters}>
      {#snippet children(rows)}
        <Leaderboard
          index={cs.index}
          sc={{ ...sc, visible: rows }}
          sort={effectiveSort}
          {onsort}
          {picks}
          suite={suiteQ}
        />
      {/snippet}
    </MoreModels>
  </ErrorBoundary>

  {#if cav.lead && caveat(cs.index).methods.length}
    <p class="caveat">
      <strong>How scores are made.</strong>
      {cav.lead}{cav.unscored}Each rule is listed on the <a href={link('/about/')}>About</a> page.
    </p>
  {/if}

  <ErrorBoundary what="the quality chart">
    <Scatter {sc} suite={suiteQ} />
  </ErrorBoundary>

  <h2>Every model on every task</h2>
  <p class="note muted">
    {#if combined}
      Score per task, grouped by section and then tier. As in the leaderboard, each row pairs a model's
      setups: a section's tasks show the model's setup for that section. Rows keep the leaderboard's order. A
      score
    {:else}
      Score per task, grouped by tier, for each model's best setup; rows keep the leaderboard's order. A score
    {/if}
    uses {sc.view.bestAttempt ? 'the highest eligible attempt' : 'the average of eligible attempts'} (&times;n marks
    repeats). A scored cell opens the latest counted run. Its page shows the checks, output and any repeats. An
    empty outlined cell has runs that don't count in this suite (an older task version, or a run marked invalid).
  </p>
  <ErrorBoundary what="the matrix">
    <MoreModels rows={scoredRows} {filterState} onfilters={goToFilters}>
      {#snippet children(rows)}
        <Matrix index={cs.index} sc={{ ...sc, visible: rows }} suite={suiteQ} />
      {/snippet}
    </MoreModels>
  </ErrorBoundary>

  <h2>Model &times; area</h2>
  <p class="note muted">
    {#if combined}
      Mean score (0&ndash;10) for each area of every section, across all tiers; each section's areas use the
      model's setup for that section.
    {:else}
      Mean score (0&ndash;10) for each area in this section, across all tiers, for each model's best setup.
    {/if}
  </p>
  <ErrorBoundary what="the heatmap">
    <MoreModels rows={scoredRows} {filterState} onfilters={goToFilters}>
      {#snippet children(rows)}
        <Heatmap index={cs.index} sc={{ ...sc, visible: rows }} suite={suiteQ} />
      {/snippet}
    </MoreModels>
  </ErrorBoundary>

  <p class="foot note muted">{footnote(cs.index, data.meta.crucible_version)}</p>
</div>

<CompareTray {picks} suite={suiteQ} />

<noscript
  ><p class="muted">The filters need JavaScript; the default leaderboard above works without it.</p></noscript
>

<style>
  .filters-top {
    scroll-margin-top: var(--space-4);
  }
  h2 {
    margin-top: var(--space-6);
  }
  .note {
    max-width: 60rem;
    font-size: var(--text-sm);
  }
  .caveat {
    max-width: 60rem;
    font-size: var(--text-sm);
    padding: var(--space-3);
    background: var(--surface-2);
    border-radius: var(--radius);
    margin: var(--space-4) 0 0;
  }
  .foot {
    margin-top: var(--space-6);
    padding-bottom: var(--space-7);
  }
  .results.loading {
    opacity: 0.5;
  }
</style>
