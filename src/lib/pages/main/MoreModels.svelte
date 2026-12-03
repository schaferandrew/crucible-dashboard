<script lang="ts">
  import type { Snippet } from 'svelte';
  import type { Row } from '$lib/core/scoring';

  let {
    rows,
    filterState,
    onfilters,
    children,
  }: {
    rows: Row[];
    filterState: object;
    onfilters: () => void;
    children: Snippet<[Row[]]>;
  } = $props();

  const batch = 10;
  let expansion = $state.raw<{ filterState: object; limit: number }>();
  const canExpand = $derived(new Set(rows.map((row) => row.model)).size > batch);
  const limit = $derived(expansion?.filterState === filterState ? expansion.limit : batch);
  const shown = $derived(canExpand ? rows.slice(0, limit) : rows);
  const remaining = $derived(rows.length - shown.length);
</script>

{@render children(shown)}

{#if canExpand}
  <div class="footer">
    <span role="status" class="muted">Showing {shown.length} of {rows.length} rows</span>
    {#if remaining}
      <button type="button" onclick={() => (expansion = { filterState, limit: limit + batch })}
        >Show {Math.min(remaining, batch)} more</button
      >
    {/if}
    <div class="filter-help">
      <span class="muted">Looking for a different model?</span>
      <button type="button" class="filters" onclick={onfilters}>Back to filters ↑</button>
    </div>
  </div>
{/if}

<style>
  .footer,
  .filter-help {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-3);
  }
  .footer {
    margin-top: var(--space-2);
    padding: var(--space-3);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    background: var(--surface-2);
    font-size: var(--text-sm);
  }
  button {
    padding: 0.45em 0.75em;
    border: 1px solid var(--border-strong);
    border-radius: var(--radius);
    background: var(--surface);
    font-weight: 600;
  }
  .filter-help {
    margin-inline-start: auto;
  }
  .filters {
    padding-inline: 0;
    border-color: transparent;
    background: transparent;
    color: var(--accent);
  }
  @media (max-width: 639px) {
    .filter-help {
      flex-basis: 100%;
      margin-inline-start: 0;
    }
  }
</style>
