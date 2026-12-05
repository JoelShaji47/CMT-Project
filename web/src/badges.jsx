// Small coloured labels used on several screens.

export function ResultBadge({ result }) {
  // pass / fail / unclear (or "none" when there are no checks)
  return <span className={`badge ${result}`}>{result}</span>;
}

export function DecisionBadge({ decision, labels }) {
  if (!decision) return <span className="muted">not decided</span>;
  return <span className={`badge decision-${decision}`}>{labels[decision] ?? decision}</span>;
}
