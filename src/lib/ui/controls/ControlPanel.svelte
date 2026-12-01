<script lang="ts">
  import { onMount } from 'svelte';
  
  // The one control panel every page uses (spec 6.3, data-model §1.2), bound to a DataContext.
  //
  //  - Section chips (Combined first), each with its task count.
  //  - Every facet as a multi-select, each option with the count it would leave given the other choices; an
  //    option that would leave nothing is disabled and shows 0 (B-19).
  //  - Tier include/exclude toggles, the provisional switch (remembered per viewer, B-13), "+ In progress".
  //  - "Filters (n on)", removable chips, Reset. Switching section prunes filter values the target lacks (B-08).
  //
  // The panel never touches the URL: the page's ContextState does (replaceState, B-02). A page passes the
  // dimensions it pins (a model page: ['model']); pinned dimensions are hidden.
  import { activeFilterCount, DIMS, type DataContext, type Dim } from '$lib/core/context';
  import { cap } from '$lib/core/format';
  import { panelCounts, panelFacet, type CountUnit } from '$lib/core/panel';
  import { changeSection, facetValueLabel, scope, type Scope } from '$lib/core/scope';
  import { viewFor } from '$lib/core/scoring';
  import { COMBINED, type Meta, type SuiteId, type SuiteIndex, type TierId } from '$lib/core/types';
  import FacetMenu from './FacetMenu.svelte';
  import SectionRadiogroup from './SectionRadiogroup.svelte';
  import { writeProvisional } from './prefs';
  import SuiteNotes from './SuiteNotes.svelte';
  import SuiteSelect from './SuiteSelect.svelte';
  import { link } from '$lib/paths';

  /** The facets a panel offers by default. A page can pass fewer or more (`maker`, `model`, `provider`, `deployment`). */
  const DEFAULT_DIMS: Dim[] = [
    'harness',
    'where',
    'hw',
    'format',
    'quant',
    'packager',
    'reasoning',
    'maker',
    'model',
  ];

  const NAMES: Record<string, { name: string; all: string }> = {
    harness: { name: 'Harness', all: 'All harnesses' },
    hw: { name: 'Hardware', all: 'All machines' },
    format: { name: 'Format', all: 'All formats' },
    quant: { name: 'Quant', all: 'All quants' },
    packager: { name: 'Packager', all: 'All packagers' },
    reasoning: { name: 'Reasoning', all: 'All reasoning levels' },
    maker: { name: 'Maker', all: 'All makers' },
    model: { name: 'Model', all: 'All models' },
    provider: { name: 'Provider', all: 'All providers' },
    deployment: { name: 'Deployment', all: 'All deployments' },
    where: { name: 'Models', all: 'All' },
  };

  let {
    index,
    meta,
    ctx,
    onctx,
    pinned = [],
    dims = DEFAULT_DIMS,
    unit = 'rows',
    showInProgress = false,
    onprogress,
    sc: scProp,
    unknownSuite = null,
    label = 'Controls',
    noun,
    count,
    hideProvisional = false,
    hideSections = false,
    hideTiers = false,
    hideEmptyFilters = false,
    pinnedCounts = false,
  }: {
    index: SuiteIndex;
    meta: Meta;
    ctx: DataContext;
    /** Called with the next context; the page applies it (ContextState.update). */
    onctx: (next: DataContext) => void;
    /** Dimensions the page pins (`['model']`, `['task']`): their facets are hidden. */
    pinned?: readonly string[];
    /** Which facets to offer, in order. */
    dims?: readonly Dim[];
    /** What the counts count: leaderboard rows, or setups (for a page with one model pinned). */
    unit?: CountUnit;
    showInProgress?: boolean;
    /** The "+ In progress" toggle is shown only when the page handles it. */
    onprogress?: (show: boolean) => void;
    /** The page's own scope, if it has one (saves recomputing it). */
    sc?: Scope;
    unknownSuite?: string | null;
    /** Accessible name of the panel region. */
    label?: string;
    /** What the count line calls what it counts (`models` by default, `setups` for unit `setups`; or `runs`...). */
    noun?: string;
    /** The page's own "shown of total", when the panel's scope isn't what the page lists (a runs page counts runs). */
    count?: { shown: number; total: number };
    /** Leave out the "Include n provisional tasks" switch. */
    hideProvisional?: boolean;
    /** Leave out the section chips. */
    hideSections?: boolean;
    /** Leave out the tier include/exclude toggles. */
    hideTiers?: boolean;
    /** Leave out the Filters button (and the filter row) when it would hold no control. */
    hideEmptyFilters?: boolean;
    /** Show each pinned dimension as a fixed chip with the count it leaves. */
    pinnedCounts?: boolean;
  } = $props();

  const sc = $derived(scProp ?? scope(index, ctx, { showInProgress }));
  const info = $derived(sc.view.info);
  const combined = $derived(sc.view.kind === 'combined');

  const sections = $derived(
    [
      ...info.modes.map((m) => ({
        id: m.id as string,
        label: m.label,
        n: viewFor(index, m.id).activeCount,
        blurb: m.blurb,
      })),
      ...(info.hasCombined
        ? [
            {
              id: COMBINED as string,
              label: info.combinedLabel,
              n: viewFor(index, COMBINED).activeCount,
              blurb: cap(info.catalog.labels.combined.blurb),
            },
          ]
        : []),
    ].sort((a, b) => Number(b.id === COMBINED) - Number(a.id === COMBINED)),
  );
  const hint = $derived(sections.find((s) => s.id === ctx.section)?.blurb ?? '');

  const shownDims = $derived(dims.filter((d) => !pinned.includes(d)));
  const facets = $derived(shownDims.map((d) => panelFacet(index, ctx, d, { unit, showInProgress })));
  // MAIN-PANEL-16: a facet with fewer than two values in the section is hidden; harness has no meaning in Combined
  const menus = $derived(
    facets.filter((f) => f.dim !== 'where' && f.distinct >= 2 && !(f.dim === 'harness' && combined)),
  );
  const whereFacet = $derived(facets.find((f) => f.dim === 'where'));
  const whereSet = $derived(ctx.filters.where);
  const counts = $derived(panelCounts(index, sc, unit));
  const inProgressCount = $derived(sc.rows.filter((r) => r.ran && r.inProgress).length);
  const showTiers = $derived(!hideTiers && sc.view.showAgg && sc.view.tiers.length > 1);
  const showWhere = $derived(!!whereFacet && whereFacet.distinct >= 2);
  const hasFilterRow = $derived(showTiers || showWhere || menus.length > 0 || !!onprogress);
  const showFilters = $derived(!hideEmptyFilters || hasFilterRow);
  const countLine = $derived({
    shown: count?.shown ?? counts.shown,
    total: count?.total ?? counts.total,
    noun: noun ?? counts.noun,
  });
  // A pinned dimension is the page's, so it is a fixed chip: its value and what it leaves in scope
  const pinnedChips = $derived(
    pinnedCounts
      ? pinned
          .filter((d): d is Dim => (DIMS as readonly string[]).includes(d) && !!ctx.filters[d as Dim]?.size)
          .flatMap((dim) => {
            const f = panelFacet(index, ctx, dim, { unit, showInProgress });
            return f.options
              .filter((o) => o.selected)
              .map((o) => ({
                text: `${NAMES[dim]?.name ?? cap(dim)} ${o.label}`,
                n: f.distinct > 0 ? o.count : null,
              }));
          })
      : [],
  );
  const provisionalTasks = $derived(
    info.tasks.filter((t) => t.status === 'provisional' && (combined || t.mode === ctx.section)),
  );

  // "Filters (n on)": pinned dimensions are the page's, not the reader's, so they don't count
  const nOn = $derived(
    activeFilterCount({
      ...ctx,
      filters: Object.fromEntries(Object.entries(ctx.filters).filter(([d]) => !pinned.includes(d))),
    }) + (showInProgress ? 1 : 0),
  );
  let open = $state(false); // the mobile "Filters" disclosure (below 640px)
  let openId: string | null = $state(null);
  let root: HTMLElement | undefined = $state();

  // Modal state for info icon in header
  let showInfoModal = $state(false);
  let dialog: HTMLDialogElement | null = null;
  let previousFocus: HTMLElement | null = null;
  let firstFocusable: HTMLElement | null = null;
  let lastFocusable: HTMLElement | null = null;

  function setFilter(dim: Dim, values: string[]) {
    const filters = { ...ctx.filters };
    if (values.length) filters[dim] = new Set(values);
    else delete filters[dim];
    onctx({ ...ctx, filters });
  }
  function toggleValue(dim: Dim, value: string) {
    const cur = new Set(ctx.filters[dim] ?? []);
    if (!cur.delete(value)) cur.add(value);
    setFilter(dim, [...cur]);
  }
  function toggleTier(id: TierId) {
    const on = new Set(sc.view.aggTiers(ctx.exclude).map((t) => t.id));
    const exclude = new Set(ctx.exclude);
    if (exclude.has(id)) exclude.delete(id);
    else if (on.size > 1) exclude.add(id);
    onctx({ ...ctx, exclude });
  }
  function reset() {
    onprogress?.(false);
    const keep = Object.fromEntries(Object.entries(ctx.filters).filter(([d]) => pinned.includes(d)));
    onctx({ ...ctx, filters: keep, exclude: new Set() });
  }
  function setProvisional(on: boolean) {
    writeProvisional(on);
    onctx({ ...ctx, provisional: on });
  }
  function summary(dim: Dim): string {
    const set = ctx.filters[dim];
    if (!set || !set.size) return NAMES[dim]?.all ?? `All ${dim}`;
    const first = facetValueLabel(index, dim, [...set][0]!);
    return set.size > 1 ? `${first} + ${set.size - 1}` : first;
  }
  function closeOnOutside(ev: MouseEvent) {
    const hit = (ev.target as Element | null)?.closest?.('[data-facet]') as HTMLElement | null;
    if (openId && hit?.dataset.facet !== openId) openId = null;
  }

  // Modal functions for info icon
  function openInfoModal() {
    previousFocus = document.activeElement as HTMLElement;
    showInfoModal = true;
    setTimeout(() => {
      if (dialog) {
        dialog.showModal();
        document.body.style.overflow = 'hidden';
        // First focusable is the close button in header
        const buttons = dialog.querySelectorAll('button');
        firstFocusable = buttons[0]! as HTMLElement;
        // Last focusable is the last footer button (Close)
        lastFocusable = buttons[buttons.length - 1]! as HTMLElement;
        // Also include the Learn More link and Upload button in focus order
        const learnMoreLink = dialog.querySelector('.modal-link a') as HTMLElement;
        if (learnMoreLink) {
          lastFocusable = learnMoreLink;
        }
        firstFocusable?.focus();
      }
    }, 0);
  }

  function closeInfoModal() {
    showInfoModal = false;
    document.body.style.overflow = '';
    setTimeout(() => previousFocus?.focus(), 0);
  }

  function handleTabKey(event: KeyboardEvent) {
    if (event.key === 'Escape' && showInfoModal) {
      event.preventDefault();
      closeInfoModal();
    } else if (event.key === 'Tab' && dialog?.open && firstFocusable && lastFocusable) {
      const activeElement = document.activeElement as HTMLElement;
      if (event.shiftKey && activeElement === firstFocusable) {
        event.preventDefault();
        lastFocusable.focus();
      } else if (!event.shiftKey && activeElement === lastFocusable) {
        event.preventDefault();
        firstFocusable?.focus();
      }
    }
  }

  const chips = $derived(
    DIMS.filter((d) => !pinned.includes(d)).flatMap((dim) =>
      [...(ctx.filters[dim] ?? [])].map((value) => ({
        dim,
        value,
        text: `${NAMES[dim]?.name ?? cap(dim)} ${facetValueLabel(index, dim, value)}`,
      })),
    ),
  );
</script>

<svelte:window onclick={closeOnOutside} />

{onMount(() => {
  window.addEventListener('keydown', handleTabKey);
  return () => window.removeEventListener('keydown', handleTabKey);
})}

<section class="panel" aria-label={label} bind:this={root}>
  <div class="row primary">
    {#if !hideSections}<SectionRadiogroup
        choices={sections}
        value={ctx.section}
        onselect={(section) => onctx(changeSection(index, ctx, section))}
      />{/if}
    <SuiteSelect {meta} value={ctx.suite} onchange={(suite: SuiteId) => onctx({ ...ctx, suite })} />
    {#if showFilters}<button
        type="button"
        class="toggle-filters"
        aria-expanded={open}
        aria-controls="panel-filters"
        onclick={() => (open = !open)}
      >
        Filters ({nOn} on) <span aria-hidden="true">{open ? '▴' : '▾'}</span>
      </button>{/if}
    <button
      type="button"
      class="info-btn"
      title="Learn more about how Crucible works"
      onclick={() => openInfoModal()}
      aria-label="Learn more about how Crucible runs tasks"
    >
      <!-- Info icon SVG -->
      <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="10"></circle>
        <line x1="12" y1="16" x2="12" y2="12"></line>
        <line x1="12" y1="8" x2="12.01" y2="8"></line>
      </svg>
    </button>
  </div>
  {#if hint}<p class="hint muted">{hint}</p>{/if}

  {#if showFilters}<div class="row filters" id="panel-filters" class:open>
      {#if showTiers}
        <div class="field">
          <span class="lbl" id="tiers-lbl">{info.overallLabel} score counts</span>
          <div class="seg" role="group" aria-labelledby="tiers-lbl">
            {#each sc.view.tiers as t (t.id)}
              {@const on = sc.view.aggTiers(ctx.exclude).some((x) => x.id === t.id)}
              {@const last = on && sc.view.aggTiers(ctx.exclude).length === 1}
              <button
                type="button"
                aria-pressed={on}
                aria-disabled={last}
                title={last
                  ? `The ${info.overallLabel} score needs at least one tier`
                  : on
                    ? `Leave ${t.label} out of the ${info.overallLabel} score`
                    : `Add ${t.label} to the ${info.overallLabel} score`}
                onclick={() => toggleTier(t.id)}
              >
                {on ? '✓ ' : ''}{t.label}
              </button>
            {/each}
          </div>
        </div>
      {/if}

      {#if whereFacet && showWhere}
        <div class="field">
          <span class="lbl" id="where-lbl">Models</span>
          <div class="seg" role="group" aria-labelledby="where-lbl">
            <button type="button" aria-pressed={!whereSet?.size} onclick={() => setFilter('where', [])}
              >All</button
            >
            {#each whereFacet.options as o (o.value)}
              <button
                type="button"
                aria-pressed={o.selected}
                aria-disabled={o.disabled}
                title={o.disabled ? `No ${o.label.toLowerCase()} models for these filters` : undefined}
                onclick={() =>
                  !o.disabled && setFilter('where', o.selected && whereSet?.size === 1 ? [] : [o.value])}
              >
                {o.label} ({o.count})
              </button>
            {/each}
          </div>
        </div>
      {/if}

      {#each menus as f (f.dim)}
        <div class="field">
          <span class="lbl" aria-hidden="true">{NAMES[f.dim]?.name ?? cap(f.dim)}</span>
          <FacetMenu
            id="facet-{f.dim}"
            label={NAMES[f.dim]?.name ?? cap(f.dim)}
            summary={summary(f.dim)}
            active={!!ctx.filters[f.dim]?.size}
            options={f.options}
            open={openId === `facet-${f.dim}`}
            onopen={() => (openId = `facet-${f.dim}`)}
            onclose={() => (openId = null)}
            ontoggle={(v) => toggleValue(f.dim, v)}
            onclear={() => setFilter(f.dim, [])}
          />
        </div>
      {/each}

      {#if onprogress}
        <div class="field">
          <span class="lbl" id="show-lbl">Show</span>
          <div class="seg" role="group" aria-labelledby="show-lbl">
            <button type="button" aria-pressed={!showInProgress} onclick={() => onprogress(false)}>
              Finished
            </button>
            <button
              type="button"
              aria-pressed={showInProgress}
              class:faint={inProgressCount === 0}
              title={inProgressCount === 0
                ? 'Every model has finished ' + (combined ? 'every section' : 'this section')
                : undefined}
              onclick={() => onprogress(true)}
            >
              + In progress ({inProgressCount})
            </button>
          </div>
        </div>
      {/if}
    </div>{/if}

  {#if combined}
    <p class="note muted">Each row pairs one setup per section that differs only in harness.</p>
  {:else if sc.view.harnesses.length === 1}
    <p class="note muted">Every {sc.view.label} run uses the {sc.view.harnesses[0]} harness.</p>
  {/if}

  {#if !hideProvisional && provisionalTasks.length}
    <div class="prov">
      <label>
        <input
          type="checkbox"
          checked={ctx.provisional}
          onchange={(e) => setProvisional(e.currentTarget.checked)}
        />
        Include {provisionalTasks.length} provisional task{provisionalTasks.length === 1 ? '' : 's'}
      </label>
      <span class="muted">
        {#if ctx.provisional}
          Scores aren't comparable to {info.catalog.suite.name}.
        {:else}
          Not yet in {info.catalog.suite.name}'s scores; off by default.
        {/if}
      </span>
    </div>
  {/if}

  <div class="foot">
    <span class="count-line" aria-live="polite"
      >Showing {countLine.shown} of {countLine.total} {countLine.noun}</span
    >
    {#each pinnedChips as c (c.text)}
      <span class="pinned"
        >{c.text}{#if c.n !== null}
          <span class="count">({c.n})</span>{/if}</span
      >
    {/each}
    <span class="chips">
      {#each chips as c (c.dim + c.value)}
        <button
          type="button"
          class="chip"
          aria-label="Remove filter: {c.text}"
          onclick={() => toggleValue(c.dim, c.value)}
        >
          {c.text} <span aria-hidden="true">&times;</span>
        </button>
      {/each}
    </span>
    {#if nOn > 0}
      <button type="button" class="reset" onclick={reset}>Reset filters</button>
    {/if}
  </div>
  <SuiteNotes {index} {meta} unknown={unknownSuite} />

  <!-- Info modal -->
  {#if showInfoModal}
    <button type="button" class="modal-backdrop" aria-label="Close modal" onclick={closeInfoModal}></button>
    <div class="modal-container" role="presentation">
      <dialog bind:this={dialog} class="modal" aria-label="How Crucible runs tasks" aria-modal="true" inert={!showInfoModal}>
        <div class="modal-header">
          <h2>How Crucible runs tasks</h2>
          <button type="button" class="close-btn" aria-label="Close (Esc)" onclick={closeInfoModal}>
            <!-- Close X SVG -->
            <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <line x1="18" y1="6" x2="6" y2="18"></line>
              <line x1="6" y1="6" x2="18" y2="18"></line>
            </svg>
          </button>
        </div>
        <div class="modal-body">
          <p>Crucible runs the same real-world prompts in multiple separate sections, each ranked on its own.</p>
          <p>Each run is scored 0–10 by automatic checks or hidden tests. Tasks come in tiers of difficulty: Spark (the basics), Temper (everyday work), Forge (frontier-level work).</p>
        </div>
        <p class="modal-link"><a href={link('/about/')} target="_blank" rel="noopener">Learn more about Crucible &rarr;</a></p>
        <div class="modal-footer">
          <button type="button" class="btn-primary" onclick={() => window.open('https://github.com/schaferandrew/crucible/issues/new', '_blank')}>Upload</button>
          <button type="button" class="btn-secondary" onclick={closeInfoModal}>Close</button>
        </div>
      </dialog>
    </div>
  {/if}
</section>

<style>
  /* Info button in header */
  .info-btn {
    background: none;
    border: none;
    cursor: pointer;
    padding: 0;
    display: flex;
    align-items: flex-start;
    justify-content: center;
    margin-left: auto;
  }

  .info-btn svg {
    color: var(--muted);
    transition: color 0.2s;
  }

  .info-btn:hover svg,
  .info-btn:focus svg {
    color: var(--fg);
  }

  .panel {
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    background: var(--surface);
    padding: var(--space-3) 0.9rem;
    margin-bottom: var(--space-4);
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3) var(--space-5);
    align-items: flex-end;
  }
  .row.primary {
    align-items: stretch;
  }
  .primary .toggle-filters {
    align-self: flex-end;
  }
  .row.filters {
    margin-top: var(--space-3);
  }
  .field {
    display: grid;
    gap: 0.2rem;
  }
  .lbl {
    font-size: var(--text-xs);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--muted);
  }
  /* The live site's segmented control: a grey tray with the chosen segment raised */
  .seg {
    display: inline-flex;
    flex-wrap: wrap;
    padding: 3px;
    background: var(--tray);
    border-radius: var(--radius);
  }
  .seg button {
    background: none;
    border: 0;
    border-radius: var(--radius-sm);
    padding: 0.3rem 0.8rem;
    font-size: var(--text-sm);
    font-weight: 600;
    color: var(--fg);
  }
  .seg button[aria-pressed='true'] {
    background: var(--surface);
    box-shadow: 0 1px 3px rgb(0 0 0 / 0.18);
  }
  .seg button.faint {
    color: var(--faint);
  }
  .seg button[aria-disabled='true'] {
    color: var(--faint);
    cursor: not-allowed;
  }
  .hint,
  .note {
    margin: var(--space-2) 0 0;
    font-size: var(--text-sm);
  }
  .prov {
    margin-top: var(--space-3);
    padding: var(--space-2) var(--space-3);
    border-radius: var(--radius);
    background: var(--warn-soft);
    color: var(--warn);
    font-size: var(--text-sm);
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-3);
  }
  .prov .muted {
    color: inherit;
  }
  .foot {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-3);
    margin-top: var(--space-3);
    min-height: 2rem;
  }
  .count-line {
    font-weight: 600;
    font-size: var(--text-sm);
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
  }
  .chip {
    background: var(--accent-soft);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-pill);
    padding: 0.1rem 0.6rem;
    font-size: var(--text-sm);
  }
  .pinned {
    border: 1px solid var(--border);
    border-radius: var(--radius-pill);
    padding: 0.1rem 0.6rem;
    font-size: var(--text-sm);
  }
  .reset {
    margin-left: auto;
    background: none;
    border: 1px solid var(--border-strong);
    border-radius: var(--radius);
    padding: 0.25rem 0.6rem;
    font-size: var(--text-sm);
  }
  .toggle-filters {
    display: none;
    width: 100%;
    background: none;
    border: 1px solid var(--border-strong);
    border-radius: var(--radius);
    padding: 0.4rem 0.6rem;
    text-align: left;
    font-size: var(--text-sm);
  }
  /* Below 640px the filter row folds behind "Filters (n on)" (MAIN-PANEL-27); Section and Suite stay */
  @media (max-width: 639px) {
    .toggle-filters {
      display: block;
    }
    .row.filters:not(.open) {
      display: none;
    }
    .seg button {
      padding: 0.3rem 0.55rem;
    }
  }
  @media (max-width: 359px) {
    .seg button {
      padding: 0.3rem 0.4rem;
      font-size: var(--text-xs);
    }
  }

  /* Modal styles */
  .modal-backdrop {
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    background: rgba(0, 0, 0, 0.5);
    z-index: 1000;
    cursor: pointer;
  }

  .modal-container {
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 1001;
    pointer-events: none;
  }

  .modal-container > * {
    pointer-events: auto;
  }

  .modal {
    max-width: 60rem;
    width: 90%;
    padding: var(--space-4);
    border-radius: var(--radius-lg);
    background: var(--surface);
    border: none;
    box-shadow: var(--shadow);
    max-height: 80vh;
    display: flex;
    flex-direction: column;
    pointer-events: auto;
  }

  .modal-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: var(--space-3);
  }

  .modal-header h2 {
    margin: 0;
    font-size: var(--text-lg);
  }

  .close-btn {
    background: none;
    border: none;
    cursor: pointer;
    padding: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--muted);
  }

  .close-btn:hover {
    color: var(--fg);
  }

  .modal-body {
    flex: 1;
    font-size: var(--text-sm);
    max-height: 60vh;
    overflow-y: auto;
  }

  .modal-link {
    margin-top: var(--space-3);
    font-size: var(--text-sm);
  }

  .modal-link a {
    color: var(--accent);
    text-decoration: underline;
    cursor: pointer;
  }

  .modal-link a:hover {
    text-decoration: none;
  }

  .modal-footer {
    display: flex;
    justify-content: flex-end;
    gap: var(--space-2);
    margin-top: var(--space-3);
    padding-top: var(--space-3);
    border-top: 1px solid var(--border);
  }

  .btn-secondary {
    background: none;
    border: 1px solid var(--border-strong);
    border-radius: var(--radius);
    padding: 0.5rem 1rem;
    font-size: var(--text-sm);
    cursor: pointer;
  }

  .btn-primary {
    display: inline-flex;
    align-items: center;
    background: var(--accent-fill);
    color: var(--on-accent);
    border: none;
    border-radius: var(--radius);
    padding: 0.5rem 1rem;
    font-size: var(--text-sm);
    cursor: pointer;
  }

  .btn-primary:hover {
    background: var(--accent);
  }

  dialog::backdrop {
    background: transparent;
  }
</style>
