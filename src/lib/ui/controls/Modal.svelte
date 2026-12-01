<script lang="ts">
  import { onMount } from 'svelte';
  import type { Snippet } from 'svelte';

  let {
    open,
    title = '',
    children,
  }: {
    open: boolean;
    title?: string;
    children?: Snippet;
  } = $props();

  let dialog: HTMLDialogElement | null = $state(null);
  let previousFocus: HTMLElement | null = $state(null);
  let firstFocusable: HTMLElement | null = $state(null);
  let lastFocusable: HTMLElement | null = $state(null);

  // Handle opening/closing via effect
  $effect(() => {
    if (open && dialog) {
      openDialog();
    } else if (!open && dialog?.open) {
      closeDialog();
    }
  });

  function openDialog() {
    previousFocus = document.activeElement as HTMLElement;
    setTimeout(() => {
      if (dialog) {
        dialog.showModal();
        document.body.style.overflow = 'hidden';
        
        // Find focusable elements for tab trapping
        const buttons = dialog.querySelectorAll('button');
        firstFocusable = buttons[0]! as HTMLElement;
        lastFocusable = buttons[buttons.length - 1]! as HTMLElement;
        firstFocusable?.focus();
      }
    }, 0);
  }

  function closeDialog() {
    if (dialog) {
      dialog.close();
      document.body.style.overflow = '';
      setTimeout(() => previousFocus?.focus(), 0);
    }
  }

  // Keyboard handlers for accessibility
  onMount(() => {
    const handler = (event: KeyboardEvent) => {
      if (!dialog?.open || !firstFocusable || !lastFocusable) return;
      
      if (event.key === 'Escape') {
        event.preventDefault();
        closeDialog();
      } else if (event.key === 'Tab') {
        const activeElement = document.activeElement as HTMLElement;
        if (event.shiftKey && activeElement === firstFocusable) {
          event.preventDefault();
          lastFocusable.focus();
        } else if (!event.shiftKey && activeElement === lastFocusable) {
          event.preventDefault();
          firstFocusable?.focus();
        }
      }
    };

    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  });
</script>

{#if open}
  <button type="button" class="modal-backdrop" aria-label="Close modal" onclick={() => closeDialog()}></button>
  <div class="modal-container">
    <dialog bind:this={dialog} class="modal" aria-modal="true">
      {#if title}<h2 class="modal-title">{title}</h2>{/if}
      <div class="modal-content">
        {@render children?.()}
      </div>
    </dialog>
  </div>
{/if}

<style>
  .modal-backdrop {
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    background: rgba(0, 0, 0, 0.5);
    z-index: 1000;
    cursor: pointer;
  }

  .modal-container {
    position: fixed;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 1001;
    pointer-events: none;
  }

  .modal-container > * {
    pointer-events: auto;
  }

  .modal {
    max-width: 60rem;
    width: 90%;
    padding: var(--space-4);
    border-radius: var(--radius-lg);
    background: var(--surface);
    border: none;
    box-shadow: var(--shadow);
    max-height: 80vh;
    display: flex;
    flex-direction: column;
  }

  .modal-title {
    margin: 0 0 var(--space-3) 0;
    font-size: var(--text-lg);
  }

  .modal-content {
    flex: 1;
    font-size: var(--text-sm);
    max-height: 60vh;
    overflow-y: auto;
  }

  dialog::backdrop {
    background: transparent;
  }
</style>