<script lang="ts">
  import { onMount } from 'svelte';
  import type { Snippet } from 'svelte';

  let {
    open,
    children,
  }: {
    open: boolean;
    children?: Snippet;
  } = $props();

  // State variables - using Svelte runes mode pattern like FacetMenu.svelte
  let dialog: HTMLDialogElement | undefined = $state();
  let previousFocus: HTMLElement | undefined = $state();
  let firstFocusable: HTMLElement | undefined = $state();
  let lastFocusable: HTMLElement | undefined = $state();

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

        // Find ALL focusable elements for tab trapping
        const focusableElements = dialog.querySelectorAll<Element>(
          'button, a, input, select, textarea, [tabindex]:not([tabindex="-1"])',
        );
        if (focusableElements.length) {
          firstFocusable = focusableElements[0]! as HTMLElement;
          lastFocusable = focusableElements[focusableElements.length - 1]! as HTMLElement;
          setTimeout(() => {
            firstFocusable?.focus();
          }, 0);
        }
      }
    }, 0);
  }

  function closeDialog() {
    if (dialog) {
      dialog.close();
      document.body.style.overflow = '';
      setTimeout(() => {
        previousFocus?.focus();
      }, 0);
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
          if (firstFocusable) {
            firstFocusable.focus();
          }
        }
      }
    };

    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  });
</script>

{#if open}
  <button type="button" class="modal-backdrop" aria-label="Close modal" onclick={() => closeDialog()}
  ></button>
  <div class="modal-container">
    <dialog bind:this={dialog} class="modal" aria-modal="true">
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

  .modal-content {
    font-size: var(--text-sm);
  }

  dialog::backdrop {
    background: transparent;
  }
</style>
