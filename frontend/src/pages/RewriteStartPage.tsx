import { Link, useParams } from "react-router-dom";
import StartPanel from "../features/rewrite/StartPanel";
import { strings } from "../strings";

export default function RewriteStartPage() {
  const { id } = useParams();
  if (!id) return null;
  return (
    <div style={{ display: "grid", gap: "var(--space-4)" }}>
      <h1 style={{ margin: 0 }}>{strings.rewrite.startTitle}</h1>
      <Link to={`/scans/${id}`}>{strings.rewrite.backToReport}</Link>
      <StartPanel scanId={id} />
    </div>
  );
}
