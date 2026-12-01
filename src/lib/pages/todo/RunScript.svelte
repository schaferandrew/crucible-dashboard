<script lang="ts">
  import { onMount } from 'svelte';
  import type { SuiteId } from '$lib/core/types';
  import { loadCellRuns, loadRun } from '$lib/data';
  import type { RunTarget } from './build';
  import { commandHarness, remainingCommand } from './command';
  import type { LeftTask } from './shape';

  let {
    suite,
    targets,
    tasks,
    disclosure = true,
  }: {
    suite: SuiteId;
    targets: ReadonlyMap<string, RunTarget>;
    tasks: readonly LeftTask[];
    disclosure?: boolean;
  } = $props();

  let command = $state<string | null>(null);
  let loading = $state(false);
  let error = $state('');
  let copyFeedback = $state<{ copied: boolean } | null>(null);

  $effect(() => {
    if (!copyFeedback?.copied) return;
    const timeout = window.setTimeout(() => (copyFeedback = null), 3000);
    return () => window.clearTimeout(timeout);
  });

  onMount(() => {
    if (!disclosure) void loadCommand();
  });

  async function loadCommand() {
    if (loading || command) return;
    loading = true;
    error = '';
    try {
      const links = await loadCellRuns(fetch, suite);
      const groups = new Map<RunTarget, LeftTask[]>();
      for (const task of tasks) {
        if (task.kind === 'awaiting-score') continue;
        const target = targets.get(task.task.id);
        if (!target) continue;
        const group = groups.get(target);
        if (group) group.push(task);
        else groups.set(target, [task]);
      }
      const commands = await Promise.all(
        [...groups].map(async ([target, group]) => {
          const setupIndex = links.setups.indexOf(target.source);
          const uuid = links.runs.find(([index]) => index === setupIndex)?.[2];
          if (!uuid) return null;
          const run = await loadRun(fetch, uuid);
          const summary = run.summary as
            { model?: { id?: unknown; reasoning?: { requested?: unknown } } } | undefined;
          const model = summary?.model?.id;
          if (typeof model !== 'string' || !model) return null;
          const requested = summary?.model?.reasoning?.requested;
          const reasoning = typeof requested === 'string' ? requested : '';
          return remainingCommand(group, model, reasoning, commandHarness(target.harnesses, reasoning));
        }),
      );
      command = commands.filter(Boolean).join('\n') || null;
      if (!command) error = 'The original Crucible model identifier is unavailable for this setup.';
      else if (commands.includes(null))
        error = 'Some commands are unavailable because a model identifier could not be found.';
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
      copyFeedback = { copied: true };
    } catch {
      copyFeedback = { copied: false };
    }
  }
</script>

{#snippet script()}
  {#if command}
    <p class="muted">Run this with the hardware and model configuration shown for this setup.</p>
    {#if error}<p role="status">{error}</p>{/if}
    <div class="script">
      <div class="toolbar">
        <span class="language">Shell</span>
        <span class="confirmation" role="status">
          {#if copyFeedback?.copied}<span>Copied</span>{/if}
        </span>
        <button type="button" aria-label="Copy script" title="Copy script" onclick={copy}>
          <svg
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.75"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
            focusable="false"
          >
            {#if copyFeedback?.copied}
              <path d="m5 12 4 4L19 6" />
            {:else}
              <rect x="8" y="3" width="8" height="4" rx="1" />
              <path d="M16 5h2a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h2" />
            {/if}
          </svg>
        </button>
      </div>
      <pre><code>{command}</code></pre>
    </div>
    <div role="status">
      {#if copyFeedback && !copyFeedback.copied}
        <p class="copy-error">Clipboard unavailable. Select and copy the command manually.</p>
      {/if}
    </div>
  {:else if error}
    <p role="status">{error}</p>
  {:else if loading}
    <p role="status">Loading script…</p>
  {/if}
{/snippet}

{#if disclosure}
  <details ontoggle={(event) => event.currentTarget.open && loadCommand()}>
    <summary>Show Crucible script</summary>
    {@render script()}
  </details>
{:else}
  {@render script()}
{/if}

<style>
  details {
    margin-top: var(--space-2);
    font-size: var(--text-sm);
  }
  summary {
    cursor: pointer;
  }
  .script {
    margin-top: var(--space-2);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-lg);
    background: var(--surface-2);
    font-weight: 400;
  }
  .toolbar {
    display: flex;
    align-items: center;
    gap: var(--space-1);
    padding: var(--space-1) var(--space-1) var(--space-1) var(--space-3);
    border-bottom: 1px solid var(--border);
    border-radius: var(--radius-lg) var(--radius-lg) 0 0;
    background: var(--tray);
  }
  .language {
    margin-inline-end: auto;
    color: var(--muted);
    font-size: var(--text-xs);
    font-weight: 600;
  }
  .confirmation span {
    display: block;
    padding: var(--space-1) var(--space-2);
    border-radius: var(--radius-pill);
    background: var(--good-soft);
    color: var(--good);
    font-size: var(--text-xs);
    font-weight: 600;
  }
  button {
    display: grid;
    place-items: center;
    flex: none;
    width: 44px;
    height: 44px;
    padding: 0;
    border: 0;
    border-radius: var(--radius);
    background: transparent;
    color: var(--fg);
  }
  button:hover,
  button:focus-visible {
    background: var(--surface);
  }
  pre {
    margin: 0;
    padding: var(--space-3);
    color: var(--fg);
    font: var(--text-sm) / var(--leading) var(--mono);
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  code {
    font: inherit;
  }
  .copy-error {
    margin: var(--space-2) 0 0;
    color: var(--bad);
  }
</style>
