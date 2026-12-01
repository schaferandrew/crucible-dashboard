<script lang="ts" generics="Value extends string">
  import type { Snippet } from 'svelte';

  const generatedId = $props.id();
  let {
    id = generatedId,
    label,
    options,
    value,
    onchange,
    leadingIcon,
  }: {
    id?: string;
    label: string;
    options: readonly { id: Value; label: string; disabled?: boolean }[];
    value: Value | undefined;
    onchange: (value: Value) => void;
    /** Decorative icon inside the select, before the selected value. */
    leadingIcon?: Snippet;
  } = $props();
</script>

<div class="field">
  <label for={id}>{label}</label>
  <div class="control">
    {#if leadingIcon}
      <span class="icon" aria-hidden="true">{@render leadingIcon()}</span>
    {/if}
    <select
      {id}
      {value}
      class:with-icon={leadingIcon}
      onchange={(event) => onchange(event.currentTarget.value as Value)}
    >
      {#each options as option (option.id)}
        <option value={option.id} disabled={option.disabled}>{option.label}</option>
      {/each}
    </select>
  </div>
</div>

<style>
  .field {
    min-width: 0;
    width: 100%;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 0.2rem;
  }
  label {
    font-size: var(--text-xs);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--muted);
  }
  .control {
    min-width: 0;
    position: relative;
  }
  .icon {
    position: absolute;
    inset-block: 0;
    inset-inline-start: var(--space-3);
    display: grid;
    place-items: center;
    width: 1rem;
    color: var(--muted);
    pointer-events: none;
  }
  select {
    box-sizing: border-box;
    max-width: 100%;
    min-height: var(--field-control-height, 2.5rem);
    width: 100%;
    border: 1px solid var(--border-strong);
    border-radius: var(--radius);
    padding: 0.3rem 0.6rem;
    background: var(--surface);
    font-size: var(--select-font-size, var(--text-sm));
  }
  .with-icon {
    padding-inline-start: var(--space-6);
  }
</style>
