import { strings } from "../strings";
import Button from "./Button";

export default function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      style={{
        border: "1px solid var(--color-fail)",
        color: "var(--color-fail)",
        background: "#fff5f5",
        borderRadius: "var(--radius)",
        padding: "var(--space-3) var(--space-4)",
        display: "flex",
        gap: 12,
        alignItems: "center",
        justifyContent: "space-between",
      }}
    >
      <span>{message}</span>
      {onRetry && <Button onClick={onRetry}>{strings.common.retry}</Button>}
    </div>
  );
}
