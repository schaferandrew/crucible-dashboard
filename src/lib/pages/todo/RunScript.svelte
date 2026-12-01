<script lang="ts">
  import type { SuiteId } from '$lib/core/types';
  import { loadCellRuns, loadRun } from '$lib/data';
  import type { RunTarget } from './build';
  import { commandHarness, remainingCommand } from './command';
  import type { LeftTask } from './shape';

  let {
    suite,
    targets,
    tasks,
  }: {
    suite: SuiteId;
    targets: ReadonlyMap<string, RunTarget>;
    tasks: readonly LeftTask[];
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

<details class="script-panel" ontoggle={(event) => event.currentTarget.open && loadCommand()}>
  <summary>
    <span class="heading">
      <svg
        width="18"
        height="18"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="1.8"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
      >
        <path d="m4 7 5 5-5 5M12 17h8" />
      </svg>
      <strong>Crucible script</strong>
      <span class="language">Shell</span>
    </span>
    <svg
      class="chevron"
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
    >
      <path d="m6 9 6 6 6-6" />
    </svg>
  </summary>
  {#if command}
    <button class="copy" type="button" aria-label="Copy script" title="Copy script" onclick={copy}>
      {#if copyFeedback?.copied}
        <span class="copied">Copied</span>
      {:else}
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
        >
          <rect x="8" y="3" width="8" height="4" rx="1" />
          <path d="M16 5h2a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h2" />
        </svg>
      {/if}
    </button>
  {/if}
  <div class="body">
    {#if command}
      <p class="muted">Run this with the hardware and model configuration shown for this setup.</p>
      {#if error}<p role="status">{error}</p>{/if}
      <pre><code>{command}</code></pre>
      {#if copyFeedback && !copyFeedback.copied}
        <p class="copy-error" role="status">Clipboard unavailable. Select and copy the command manually.</p>
      {/if}
    {:else if error}
      <p role="status">{error}</p>
    {:else if loading}
      <p role="status">Loading script…</p>
    {/if}
  </div>
</details>

<style>
  .script-panel {
    position: relative;
    margin-top: var(--space-2);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-lg);
    background: var(--surface-2);
    font-size: var(--text-sm);
    overflow: hidden;
  }
  summary {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
    min-height: 3rem;
    padding: var(--space-2) var(--space-3);
    background: var(--tray);
    cursor: pointer;
    list-style: none;
  }
  summary::-webkit-details-marker {
    display: none;
  }
  summary:focus-visible {
    outline: 2px solid var(--focus);
    outline-offset: -2px;
  }
  .heading {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--space-2);
    min-width: 0;
  }
  .heading strong {
    font-size: var(--text-md);
  }
  .language {
    padding: 0.15rem 0.55rem;
    border-radius: var(--radius-pill);
    background: var(--surface);
    color: var(--muted);
    font-size: var(--text-xs);
    font-weight: 600;
  }
  .chevron {
    flex: none;
    margin-inline-start: auto;
  }
  details[open] .chevron {
    transform: rotate(180deg);
  }
  details[open] summary {
    padding-inline-end: 4.5rem;
    border-bottom: 1px solid var(--border);
  }
  .copy {
    position: absolute;
    top: 0.25rem;
    right: 2.8rem;
    display: grid;
    place-items: center;
    height: 2.5rem;
    min-width: 2.5rem;
    padding: 0 var(--space-1);
    border: 0;
    border-radius: var(--radius);
    background: transparent;
    color: var(--fg);
    cursor: pointer;
  }
  .copy:hover,
  .copy:focus-visible {
    background: var(--surface);
  }
  .copied {
    color: var(--good);
    font-size: var(--text-xs);
    font-weight: 600;
  }
  .body {
    padding: var(--space-3);
  }
  .body p {
    margin: 0 0 var(--space-2);
  }
  pre {
    margin: 0;
    padding: var(--space-3);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius);
    background: var(--tray);
    color: var(--fg);
    font: var(--text-sm) / var(--leading) var(--mono);
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  code {
    font: inherit;
  }
  .copy-error {
    margin-top: var(--space-2) !important;
    color: var(--bad);
  }
</style>
