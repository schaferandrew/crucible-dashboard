<script lang="ts">
  import type { Snippet } from 'svelte';

  let {
    open,
    onclose,
    labelledby,
    children,
  }: {
    open: boolean;
    onclose: () => void;
    labelledby: string;
    children?: Snippet;
  } = $props();

  let dialog: HTMLDialogElement | undefined = $state();

  $effect(() => {
    if (open && dialog && !dialog.open) dialog.showModal();
    else if (!open && dialog?.open) dialog.close();
  });

  function closeOnBackdrop(event: MouseEvent & { currentTarget: HTMLDialogElement }) {
    if (event.target !== event.currentTarget) return;
    const { left, right, top, bottom } = event.currentTarget.getBoundingClientRect();
    if (event.clientX < left || event.clientX > right || event.clientY < top || event.clientY > bottom) {
      event.currentTarget.close();
    }
  }
</script>

<dialog
  bind:this={dialog}
  class="modal"
  aria-labelledby={labelledby}
  onclose={() => {
    if (!dialog?.open) onclose();
  }}
  onclick={closeOnBackdrop}
>
  <div class="modal-content">
    {@render children?.()}
  </div>
</dialog>

<style>
  :global(html):has(.modal[open]) {
    overflow: hidden;
  }

  .modal {
    max-width: 60rem;
    width: 90%;
    padding: var(--space-4);
    border-radius: var(--radius-lg);
    background: var(--surface);
    color: var(--fg);
    border: none;
    box-shadow: var(--shadow);
    max-height: 80vh;
    overscroll-behavior: contain;
  }

  .modal-content {
    font-size: var(--text-sm);
  }

  .modal::backdrop {
    background: rgb(0 0 0 / 0.5);
  }
</style>
