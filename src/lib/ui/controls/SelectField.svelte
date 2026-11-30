<script lang="ts" generics="Value extends string">
  let {
    id,
    label,
    options,
    value,
    onchange,
  }: {
    id: string;
    label: string;
    options: readonly { id: Value; label: string }[];
    value: Value;
    onchange: (value: Value) => void;
  } = $props();
</script>

<div class="field">
  <label for={id}>{label}</label>
  <select {id} {value} onchange={(event) => onchange(event.currentTarget.value as Value)}>
    {#each options as option (option.id)}
      <option value={option.id}>{option.label}</option>
    {/each}
  </select>
</div>

<style>
  .field {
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
  select {
    min-height: 2.5rem;
    width: 100%;
    border: 1px solid var(--border-strong);
    border-radius: var(--radius);
    padding: 0.3rem 0.6rem;
    background: var(--surface);
    font-size: var(--text-sm);
  }
</style>
