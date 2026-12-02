<script lang="ts" generics="T">
  import type { Snippet } from 'svelte';

  let {
    items,
    size,
    label,
    children,
  }: {
    items: readonly T[];
    size: number;
    label: string;
    children: Snippet<[readonly T[]]>;
  } = $props();

  let selection = $state.raw<{ items: readonly T[]; page: number }>();
  const page = $derived(selection?.items === items ? selection.page : 0);
  const offset = $derived(Math.min(page * size, Math.max(0, Math.ceil(items.length / size) - 1) * size));
  const end = $derived(Math.min(offset + size, items.length));

  function move(direction: number) {
    const next = offset + direction * size;
    if (next < 0 || next >= items.length) return;
    selection = { items, page: next / size };
  }
</script>

<div>
  {#if items.length > size}
    <nav aria-label="{label} pagination">
      <span aria-live="polite">{offset + 1}–{end} of {items.length}</span>
      <div class="buttons">
        <button type="button" aria-disabled={offset === 0} onclick={() => move(-1)}>Previous</button>
        <button type="button" aria-disabled={end === items.length} onclick={() => move(1)}>Next</button>
      </div>
    </nav>
  {/if}
  {@render children(items.slice(offset, end))}
</div>

<style>
  nav,
  .buttons {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }
  nav {
    flex-wrap: wrap;
    justify-content: space-between;
    margin-bottom: var(--space-2);
    color: var(--muted);
    font-size: var(--text-sm);
    font-variant-numeric: tabular-nums;
  }
  button {
    min-height: 44px;
    min-width: 56px;
    padding: 0 var(--space-3);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius);
    background: var(--surface);
    color: var(--fg);
  }
  button[aria-disabled='true'] {
    opacity: 0.5;
    cursor: default;
  }
</style>
