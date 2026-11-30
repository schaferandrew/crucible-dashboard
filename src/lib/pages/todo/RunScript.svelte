<script lang="ts">
  import type { Setup, SuiteId } from '$lib/core/types';
  import { loadCellRuns, loadRun } from '$lib/data';
  import { remainingCommand } from './command';
  import type { LeftTask } from './shape';

  let { suite, setup, tasks }: { suite: SuiteId; setup: Setup; tasks: readonly LeftTask[] } = $props();

  let command = $state<string | null>(null);
  let loading = $state(false);
  let error = $state('');
  let copyStatus = $state('');

  async function show(event: Event) {
    if (!(event.currentTarget as HTMLDetailsElement).open || loading || command) return;
    loading = true;
    error = '';
    try {
      const links = await loadCellRuns(fetch, suite);
      const setupIndex = links.setups.indexOf(setup.id);
      const uuid = links.runs.find(([index]) => index === setupIndex)?.[2];
      if (uuid) {
        const run = await loadRun(fetch, uuid);
        const summary = run.summary as
          { model?: { id?: unknown; reasoning?: { requested?: unknown } } } | undefined;
        const model = summary?.model?.id;
        const reasoning = summary?.model?.reasoning?.requested;
        if (typeof model === 'string' && model) {
          command = remainingCommand(
            tasks,
            model,
            typeof reasoning === 'string' ? reasoning : '',
            setup.harness,
          );
        }
      }
      if (!command) error = 'The original Crucible model identifier is unavailable for this setup.';
    } catch {
      error = 'Could not load the original run. Close and reopen to try again.';
    } finally {
      loading = false;
    }
  }

  async function copy() {
    if (!command) return;
    try {
      await navigator.clipboard.writeText(command);
      copyStatus = 'Copied';
    } catch {
      copyStatus = 'Select the command to copy it manually.';
    }
  }
</script>

<details ontoggle={show}>
  <summary>Show Crucible script</summary>
  {#if command}
    <p class="muted">Run this with the hardware and model configuration shown for this setup.</p>
    <pre><code>{command}</code></pre>
    <button type="button" onclick={copy}>Copy script</button>
    <span role="status">{copyStatus}</span>
  {:else if error}
    <p role="status">{error}</p>
  {:else if loading}
    <p role="status">Loading script…</p>
  {/if}
</details>

<style>
  details {
    margin-top: var(--space-2);
    font-size: var(--text-sm);
  }
  summary {
    cursor: pointer;
  }
  pre {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    padding: var(--space-2);
    border: 1px solid var(--border);
    border-radius: var(--radius);
  }
</style>
