<script lang="ts">
  // The leaderboard column chart (MAIN-BARS-*): hand-written SVG, with a visually hidden table of the same
  // numbers. Plots the Overall score (B-15).
  import { onDestroy, tick } from 'svelte';
  import { fmtCost, fmtScore, fmtSeconds } from '$lib/core/format';
  import type { Row } from '$lib/core/scoring';
  import { setupLabel } from '$lib/labels';
  import { modelHref } from '$lib/paths';
  import { barRows, layoutBars, barName, type BarLayout } from './bars';
  import ModelRef from './ModelRef.svelte';

  let {
    rows,
    yMax,
    label,
    coverageMin,
    suite,
    onfilter,
  }: {
    rows: Row[];
    yMax: number;
    label: string;
    coverageMin: number;
    suite?: string;
    onfilter: (model: string) => void;
  } = $props();

  const id = $props.id();
  let box = $state(0);
  let wrap = $state<HTMLDivElement>();
  let card = $state<HTMLElement>();
  let hover = $state.raw<{ row: Row; anchor: SVGAElement; x: number; y: number; scrollLeft: number }>();
  let timer: ReturnType<typeof setTimeout>;
  const list = $derived(barRows(rows));
  const width = $derived(box || 560);
  const lay = $derived(layoutBars(list, yMax, width));
  const kinds = $derived({ local: list.some((r) => r.local), cloud: list.some((r) => !r.local) });
  const anyPartial = $derived(list.some((r) => r.overall.partial));
  const active = $derived(hover && list.includes(hover.row) ? hover : undefined);

  function show(row: Row, anchor: SVGAElement, clientX: number, clientY: number) {
    const bounds = wrap?.getBoundingClientRect();
    if (!bounds) return;
    const cardWidth = Math.min(248, bounds.width);
    const x = clientX - bounds.left;
    const y = clientY - bounds.top;
    const left = x + 8 + cardWidth <= bounds.width ? x + 8 : Math.max(0, x - cardWidth - 8);
    hover = {
      row,
      anchor,
      x: left,
      y: Math.max(0, Math.min(y - 20, bounds.height - 180)),
      scrollLeft: anchor.closest('.scroller')?.scrollLeft ?? 0,
    };
  }

  function enter(event: PointerEvent, row: Row) {
    if (event.pointerType !== 'mouse' || card?.contains(document.activeElement)) return;
    clearTimeout(timer);
    const anchor = event.currentTarget as SVGAElement;
    timer = setTimeout(
      () => {
        if (anchor.matches(':hover')) show(row, anchor, event.clientX, event.clientY);
      },
      active ? 130 : 0,
    );
  }

  function dismiss() {
    clearTimeout(timer);
    hover = undefined;
  }

  function leave() {
    clearTimeout(timer);
    if (!card?.contains(document.activeElement)) timer = setTimeout(dismiss, 260);
  }

  async function barKeys(event: KeyboardEvent, row: Row) {
    if (event.key !== 'ArrowDown') return;
    event.preventDefault();
    clearTimeout(timer);
    const anchor = event.currentTarget as SVGAElement;
    const bounds = anchor.getBoundingClientRect();
    show(row, anchor, bounds.right - 12, bounds.top + 32);
    await tick();
    card?.querySelector<HTMLAnchorElement>('.model-action')?.focus();
  }

  function escape(event: KeyboardEvent) {
    if (event.key !== 'Escape' || !active) return;
    if (card?.contains(document.activeElement)) active.anchor.focus();
    dismiss();
  }

  onDestroy(() => clearTimeout(timer));
</script>

<svelte:window onkeydown={escape} />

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
        class:is-active={b.row === active?.row}
        onpointerenter={(event) => enter(event, b.row)}
        onpointerleave={leave}
        onkeydown={(event) => barKeys(event, b.row)}
        aria-keyshortcuts="ArrowDown"
        aria-label="Open model page for {b.row.label}: {label} {fmtScore(b.score)} of {yMax}{b.row.overall
          .partial
          ? ', partial'
          : ''}{b.row.inProgress ? ', in progress' : ''}"
      >
        <rect class="hit" x={b.hx} y={b.hy} width={b.hw} height={b.hh} />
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
    Select a bar or model name to open its page.
    <span class="hover-hint">Hover over a bar for model actions.</span>
    {lay.width > width ? 'Scroll sideways for more models.' : ''}
  </p>
  <div class="chart-wrap" bind:clientWidth={box} bind:this={wrap}>
    <div class="plot">
      <svg class="axis" width={lay.left} height={lay.height} aria-hidden="true">
        {#each lay.ticks as t (t.v)}
          <text x={lay.left - 8} y={t.y + 4} text-anchor="end">{t.v}</text>
        {/each}
      </svg>
      <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
      <div
        class="scroller"
        onscroll={(event) => {
          if (active && active.scrollLeft !== event.currentTarget.scrollLeft) dismiss();
        }}
        role="region"
        aria-label="Leaderboard chart, scroll horizontally"
        tabindex={lay.width > width ? 0 : undefined}
      >
        {@render chart(lay)}
      </div>
    </div>
    {#if active}
      <section
        class="model-card"
        aria-label={active.row.label}
        style:left={`${active.x}px`}
        style:top={`${active.y}px`}
        bind:this={card}
        onpointerenter={() => clearTimeout(timer)}
        onpointerleave={leave}
        onfocusin={() => clearTimeout(timer)}
        onfocusout={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) dismiss();
        }}
      >
        <div><ModelRef row={active.row} {suite} /></div>
        <span class="muted">{setupLabel(active.row)}</span>
        <span>
          {label}
          {fmtScore(active.row.overall.score)} of {yMax}{active.row.overall.partial
            ? ' (partial)'
            : ''}{active.row.inProgress ? ' · in progress' : ''}
        </span>
        <span
          >Time per task {fmtSeconds(active.row.time)} · Cost {fmtCost(
            active.row.cost,
            active.row.local,
          )}</span
        >
        <a class="model-action" href={modelHref(active.row.model, suite)}>Open model page</a>
        <button
          type="button"
          onclick={() => {
            onfilter(active.row.model);
            dismiss();
          }}>Filter to this model</button
        >
      </section>
    {/if}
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
  .hover-hint {
    display: none;
  }
  @media (any-hover: hover) {
    .hover-hint {
      display: inline;
    }
  }
  .model-card {
    position: absolute;
    z-index: 3;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: var(--space-2);
    width: min(248px, 100%);
    padding: var(--space-3);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius);
    background: var(--surface);
    box-shadow: var(--shadow);
    font-size: var(--text-sm);
    overflow-wrap: anywhere;
  }
  .model-card a,
  .model-card button {
    justify-self: start;
  }
  .model-card button {
    padding: 0;
    border: 0;
    background: none;
    color: var(--accent);
    text-decoration: underline;
  }
  .chart-wrap {
    position: relative;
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
  @media (hover: hover) {
    .hit:hover {
      fill: var(--accent);
      fill-opacity: 0.07;
    }
  }
  a.is-active .hit {
    fill: var(--accent);
    fill-opacity: 0.07;
  }
  a:focus-visible .hit {
    stroke: var(--focus);
    stroke-width: 2;
  }
</style>
