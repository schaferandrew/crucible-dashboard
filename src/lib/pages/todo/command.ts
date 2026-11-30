import type { LeftTask } from './shape';

function shellArg(value: string): string {
  return /^[a-zA-Z0-9_][a-zA-Z0-9_./:@+-]*$/.test(value) ? value : "'" + value.replaceAll("'", "'\\''") + "'";
}

export function remainingCommand(
  tasks: readonly LeftTask[],
  model: string,
  reasoning: string,
  harness?: string,
): string | null {
  const ids = tasks.filter((task) => task.kind !== 'awaiting-score').map((task) => task.task.id);
  if (!ids.length) return null;
  const args = [...ids.map(shellArg), '--model', shellArg(model)];
  if (harness && harness !== 'direct') args.push('--agent', shellArg(harness));
  if (reasoning && reasoning !== 'default') args.push('--reasoning', shellArg(reasoning));
  return 'crucible run ' + args.join(' ');
}

/** Preserve a recorded harness. For a new section, prefer Pi when the run sets a reasoning level. */
export function commandHarness(harnesses: readonly string[], reasoning: string): string | undefined {
  return reasoning && reasoning !== 'default' && harnesses.includes('pi') ? 'pi' : harnesses[0];
}
