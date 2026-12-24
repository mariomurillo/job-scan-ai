export default function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <span role="status" aria-label={label} style={{ display: "inline-flex" }}>
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
        <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray="28" strokeLinecap="round">
          <animateTransform attributeName="transform" type="rotate" from="0 8 8" to="360 8 8" dur="0.8s" repeatCount="indefinite" />
        </circle>
      </svg>
    </span>
  );
}
