// AmbiguityBadge — "Clear" or "Ambiguous" pill, with the checker's reason next to it.
export default function AmbiguityBadge({ isAmbiguous, reason, compact = false }) {
  if (isAmbiguous === undefined || isAmbiguous === null) return null;
  return (
    <span className={`amb ${isAmbiguous ? "amb-yes" : "amb-no"}`}>
      <span className="amb-pill">{isAmbiguous ? "Ambiguous" : "Clear"}</span>
      {!compact && reason && <span className="amb-reason">{reason}</span>}
    </span>
  );
}
