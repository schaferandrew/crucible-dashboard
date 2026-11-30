<script lang="ts">
  // The suite <select> (SUITE-01): shown only when two or more suites are visible, the current one marked.
  // Hidden suites are not in `meta.suites` at all (B-10), so they can't appear here.
  import type { Meta, SuiteId } from '$lib/core/types';
  import SelectField from './SelectField.svelte';

  let {
    meta,
    value,
    onchange,
    id = 'suite',
  }: { meta: Meta; value: SuiteId; onchange: (suite: SuiteId) => void; id?: string } = $props();

  const options = $derived(
    meta.suites.map((suite) => ({
      id: suite.id,
      label: suite.label + (suite.id === meta.current_suite ? ' (current)' : ''),
    })),
  );
</script>

{#if meta.suites.length > 1}
  <SelectField {id} label="Suite" {options} {value} {onchange} />
{/if}
