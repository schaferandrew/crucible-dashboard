import type { LeftTask } from './shape';

function shellArg(value: string): string {
  return /^[a-zA-Z0-9_][a-zA-Z0-9_./:@+-]*$/.test(value) ? value : "'" + value.replaceAll("'", "'\\''") + "'";
}

// Setup labels can include provider defaults such as "on" or "xhigh" that the CLI cannot request.
const explicitReasoning = new Set(['off', 'low', 'medium', 'high']);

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
  const canSetReasoning = !harness || harness === 'direct' || harness === 'pi';
  args.push('--reasoning', canSetReasoning && explicitReasoning.has(reasoning) ? reasoning : 'default');
  return 'crucible run ' + args.join(' ');
}

/** Preserve a recorded harness. For a new section, prefer Pi when the run sets a reasoning level. */
export function commandHarness(harnesses: readonly string[], reasoning: string): string | undefined {
  return explicitReasoning.has(reasoning) && harnesses.includes('pi') ? 'pi' : harnesses[0];
}
