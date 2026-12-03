<script lang="ts">
  // The leaderboard column chart (MAIN-BARS-*): hand-written SVG, with a visually hidden table of the same
  // numbers. Plots the Overall score (B-15).
  import { fmtCost, fmtScore, fmtSeconds } from '$lib/core/format';
  import type { Row } from '$lib/core/scoring';
  import { modelHref } from '$lib/paths';
  import { barRows, layoutBars, barName, type BarLayout } from './bars';

  let {
    rows,
    yMax,
    label,
    coverageMin,
    suite,
    selectedKey,
    onselect,
  }: {
    rows: Row[];
    yMax: number;
    label: string;
    coverageMin: number;
    suite?: string;
    selectedKey?: string;
    onselect: (key: string | null) => void;
  } = $props();

  const id = $props.id();
  let box = $state(0);
  let scroller = $state<HTMLDivElement>();
  const list = $derived(barRows(rows));
  const width = $derived(box || 560);
  const lay = $derived(layoutBars(list, yMax, width));
  const kinds = $derived({ local: list.some((r) => r.local), cloud: list.some((r) => !r.local) });
  const anyPartial = $derived(list.some((r) => r.overall.partial));
  const active = $derived(list.find((row) => row.rowKey === selectedKey));

  function activate(event: MouseEvent, row: Row) {
    if (
      row.rowKey === selectedKey ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    )
      return;
    event.preventDefault();
    onselect(row.rowKey);
  }

  function clearSelection() {
    scroller?.querySelector<SVGAElement>('a.is-selected')?.focus();
    onselect(null);
  }
</script>

{#snippet chart(lay: BarLayout)}
  <svg
    class="chart"
    width={lay.width - lay.left}
    height={lay.height}
    viewBox="{lay.left} 0 {lay.width - lay.left} {lay.height}"
    role="group"
    aria-label="{label} scores, highest first"
  >
    <defs>
      {#each ['local', 'cloud'] as k (k)}
        <pattern
          id="{id}-hatch-{k}"
          width="6"
          height="6"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(45)"
        >
          <rect width="6" height="6" class="f-{k}" opacity="0.35" />
          <rect width="3" height="6" class="f-{k}" />
        </pattern>
      {/each}
    </defs>
    {#each lay.ticks as t (t.v)}
      <line class={t.v ? 'grid' : 'baseline'} x1={lay.left} x2={lay.width - lay.right} y1={t.y} y2={t.y} />
    {/each}
    {#each lay.bars as b (b.row.rowKey)}
      <path
        class="bar f-{b.kind}"
        class:inprog={b.row.inProgress}
        d={b.path}
        fill={b.row.overall.partial ? `url(#${id}-hatch-${b.kind})` : undefined}
      />
      <text class="value" x={b.vx} y={b.vy} text-anchor="middle">{fmtScore(b.score)}</text>
      <a
        href={modelHref(b.row.model, suite)}
        class:is-selected={b.row.rowKey === selectedKey}
        onclick={(event) => activate(event, b.row)}
        aria-label="{b.row.rowKey === selectedKey ? 'Open model page for' : 'Filter results by'} {b.row
          .label}: {label} {fmtScore(b.score)} of {yMax}{b.row.overall.partial ? ', partial' : ''}{b.row
          .inProgress
          ? ', in progress'
          : ''}"
      >
        <rect class="hit" x={b.hx} y={b.hy} width={b.hw} height={b.hh} />
        <g
          class="model-cue"
          transform="translate({b.vx},{b.h >= 28 ? b.y + 5 : b.vy - 24})"
          aria-hidden="true"
        >
          <rect x="-25" width="50" height="19" rx="4" />
          <text y="13" text-anchor="middle">{b.row.rowKey === selectedKey ? 'Open' : 'Filter'}</text>
        </g>
      </a>
    {/each}
    {#each lay.bars as b (b.row.rowKey)}
      <a class="name-link" href={modelHref(b.row.model, suite)} aria-label="Model page for {b.row.label}">
        <text class="name" text-anchor="end" transform="translate({b.nx},{b.ny}) rotate(-45)">{b.shown}</text>
      </a>
    {/each}
  </svg>
{/snippet}

{#snippet numbers(page: readonly Row[])}
  <div class="visually-hidden">
    <table>
      <caption>{label} score for each model, best first</caption>
      <thead
        ><tr><th>Model</th><th>{label}</th><th>Partial</th><th>Time per task</th><th>Cost per task</th></tr
        ></thead
      >
      <tbody>
        {#each page as r (r.rowKey)}
          <tr
            ><th scope="row">{barName(r)}</th><td>{fmtScore(r.overall.score)}</td><td
              >{r.overall.partial ? 'partial' : 'no'}</td
            ><td>{fmtSeconds(r.time)}</td><td>{fmtCost(r.cost, r.local)}</td></tr
          >
        {/each}
      </tbody>
    </table>
  </div>
{/snippet}

{#if list.length}
  <div class="legend" aria-hidden="false">
    {#if kinds.local}<span class="item"><span class="sw local"></span>Local</span>{/if}
    {#if kinds.cloud}<span class="item"><span class="sw cloud"></span>Cloud</span>{/if}
    {#if anyPartial}<span class="item"
        ><span class="sw partial"></span>Partial: a tier has under {Math.round(coverageMin * 100)}% of its
        tasks scored</span
      >{/if}
  </div>
  <p class="hint muted">
    Select a bar to filter the results below, or select a model name to open its page.
    {lay.width > width ? 'Scroll sideways for more models.' : ''}
  </p>
  <div class="chart-wrap" bind:clientWidth={box}>
    <div class="plot">
      <svg class="axis" width={lay.left} height={lay.height} aria-hidden="true">
        {#each lay.ticks as t (t.v)}
          <text x={lay.left - 8} y={t.y + 4} text-anchor="end">{t.v}</text>
        {/each}
      </svg>
      <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
      <div
        class="scroller"
        bind:this={scroller}
        role="region"
        aria-label="Leaderboard chart, scroll horizontally"
        tabindex={lay.width > width ? 0 : undefined}
      >
        {@render chart(lay)}
      </div>
    </div>
    <div class="bar-selection">
      <span role="status">
        {#if active}Showing results for <strong>{active.setup.labels.model ?? active.label}</strong>. Select
          the same bar again to open its model page.{/if}
      </span>
      {#if active}<button type="button" onclick={clearSelection}>Show all models</button>{/if}
    </div>
    {@render numbers(list)}
  </div>
{/if}

<style>
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-4);
    font-size: var(--text-sm);
    color: var(--muted);
    margin-bottom: var(--space-2);
  }
  .item {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .sw {
    width: 12px;
    height: 12px;
    border-radius: 3px;
    display: inline-block;
  }
  .sw.local {
    background: var(--local);
  }
  .sw.cloud {
    background: var(--cloud);
  }
  .sw.partial {
    background: repeating-linear-gradient(135deg, var(--border-strong) 0 3px, transparent 3px 6px);
    border: 1px solid var(--border-strong);
  }
  .hint {
    font-size: var(--text-sm);
  }
  .bar-selection {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: var(--space-2);
    font-size: var(--text-sm);
  }
  .bar-selection button {
    color: var(--accent);
    background: none;
    border: 0;
    padding: var(--space-2);
    text-decoration: underline;
  }
  .chart-wrap {
    width: 100%;
    margin-bottom: var(--space-4);
  }
  .chart {
    display: block;
    max-width: 100%;
  }
  .plot {
    display: flex;
  }
  .axis {
    flex: none;
  }
  .scroller {
    flex: 1;
    min-width: 0;
    overflow-x: auto;
    overscroll-behavior-x: contain;
  }
  .scroller .chart {
    max-width: none;
  }
  .f-local {
    fill: var(--local);
  }
  .f-cloud {
    fill: var(--cloud);
  }
  .grid {
    stroke: var(--border);
  }
  .baseline {
    stroke: var(--border-strong);
  }
  .axis,
  .name {
    font-size: 11px;
    fill: var(--muted);
  }
  .name-link:hover .name,
  .name-link:focus-visible .name {
    fill: var(--accent);
    text-decoration: underline;
  }
  .value {
    font-size: 11px;
    font-weight: 700;
    fill: var(--fg);
  }
  .bar.inprog {
    opacity: 0.45;
  }
  .hit {
    fill: transparent;
    cursor: pointer;
  }
  .model-cue {
    visibility: hidden;
    pointer-events: none;
  }
  .model-cue rect {
    fill: var(--surface);
    stroke: var(--border-strong);
  }
  .model-cue text {
    fill: var(--fg);
    font-size: 11px;
    font-weight: 600;
  }
  @media (hover: hover) {
    .hit:hover {
      fill: var(--accent);
      fill-opacity: 0.07;
    }
    a:hover .model-cue {
      visibility: visible;
    }
  }
  a.is-selected .hit {
    fill: var(--accent);
    fill-opacity: 0.07;
  }
  a:focus-visible .hit {
    stroke: var(--focus);
    stroke-width: 2;
  }
  a.is-selected .model-cue,
  a:focus-visible .model-cue {
    visibility: visible;
  }
</style>
