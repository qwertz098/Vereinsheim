// The order of a plan's parts: a list that runs through the phases one after the other. New parts go to the end of
// their phase; a part moves only within its phase, and changing the phase puts it at the end of the new one.
interface Part {
  phase: string;
}

export function insertPart<P extends Part>(parts: P[], part: P, phases: string[]): P[] {
  const at = parts.findLastIndex((p) => phases.indexOf(p.phase) <= phases.indexOf(part.phase)) + 1;
  return parts.toSpliced(at, 0, part);
}

/** The next part of the same phase above (by −1) or below (1); −1 when there is none. */
export function neighbour(parts: Part[], index: number, by: -1 | 1): number {
  const phase = parts[index]?.phase;
  return by < 0 ? parts.findLastIndex((p, n) => n < index && p.phase === phase) : parts.findIndex((p, n) => n > index && p.phase === phase);
}

export function movePart<P extends Part>(parts: P[], index: number, by: -1 | 1): P[] {
  const to = neighbour(parts, index, by);
  const [a, b] = [parts[index], parts[to]];
  return a && b ? parts.with(index, b).with(to, a) : parts;
}

export function setPhase<P extends Part>(parts: P[], index: number, phase: string, phases: string[]): P[] {
  const part = parts[index];
  return part && part.phase !== phase ? insertPart(parts.toSpliced(index, 1), { ...part, phase }, phases) : parts;
}
