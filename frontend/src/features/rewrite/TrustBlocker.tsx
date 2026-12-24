import { Link } from "react-router-dom";
import type { TrustReport } from "../../api/rewriteTypes";
import Card from "../../components/Card";
import { strings } from "../../strings";

export default function TrustBlocker({ trust, scanId }: { trust: TrustReport; scanId: string }) {
  const t = strings.rewrite;
  const lang = trust.blockers.some((b) => b.code === "unsupported_language");
  return (
    <Card title={t.blockerTitle}>
      <p>{t.blockerIntro}</p>
      <ul>
        {trust.blockers.map((b) => (
          <li key={b.code}>{t.blockerCodes[b.code] ?? t.blockerFallback}</li>
        ))}
      </ul>
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        {lang ? (
          <Link to={`/?from=${scanId}`}>{t.actionEnglish}</Link>
        ) : (
          <>
            <Link to={`/?from=${scanId}`}>{t.actionPaste}</Link>
            <Link to={`/?from=${scanId}`}>{t.actionUpload}</Link>
          </>
        )}
      </div>
    </Card>
  );
}
