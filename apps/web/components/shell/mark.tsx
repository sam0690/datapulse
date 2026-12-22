/* DataPulse mark: a pulse line on a square. Drawn for this product, filled with ink. */
export function Mark({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" role="img" aria-label="DataPulse" fill="none">
      <rect width="24" height="24" rx="4" fill="var(--ink)" />
      <path
        d="M3.5 12.5h4l2-5 3.5 9 2.5-6.5 1 2.5h4"
        stroke="var(--bg)"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
