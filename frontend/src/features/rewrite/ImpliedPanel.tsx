import type { Change, ImpliedSkill, PatchBody, Rewrite } from "../../api/rewriteTypes";
import Button from "../../components/Button";
import { strings } from "../../strings";
import type { Selection } from "./provenance";
import ProvenanceChain from "./ProvenanceChain";

interface Props {
  rewrite: Rewrite;
  disabled: boolean;
  onPatch: (b: PatchBody) => void;
  onSelect: (s: Selection) => void;
}

export default function ImpliedPanel({ rewrite, disabled, onPatch, onSelect }: Props) {
  const t = strings.rewrite.review;
  const proposed = rewrite.implied.filter((i) => i.status === "proposed" && i.change_id);
  if (rewrite.implied.length === 0) return null;
  const byId = new Map<string, Change>(rewrite.changes.map((c) => [c.id, c]));
  const spanText = (id: string | undefined) => {
    const sp = rewrite.source.spans.find((s) => s.id === id);
    return sp ? rewrite.source.text.slice(sp.start, sp.end) : "";
  };
  const decide = (cid: string, d: "accepted" | "rejected") => onPatch({ decisions: [{ change_id: cid, decision: d }] });
  const acceptAll = () => {
    if (!window.confirm(t.confirmAllImplied(proposed.length))) return;
    onPatch({ decisions: proposed.map((i) => ({ change_id: i.change_id as string, decision: "accepted" as const })) });
  };
  const card = (i: ImpliedSkill) => {
    const ch = i.change_id ? byId.get(i.change_id) : undefined;
    const impl = ch?.implication;
    const chain = impl?.chain ?? i.evidence.chain;
    const tier = chain.some((h) => h.tier === "likely") ? "likely" : "strong";
    const anchor = impl?.anchor ?? i.evidence.anchor ?? "";
    const spans = impl?.anchor_spans ?? i.evidence.spans;
    return (
      <li key={i.canonical} data-implied={i.canonical} style={{ listStyle: "none", border: "1px solid var(--color-border)", borderRadius: "var(--radius)", padding: "var(--space-3)", marginBottom: 8 }}>
        <strong>{i.display}</strong> <span>{tier === "likely" ? t.likelyTier : t.strongTier}</span>
        {tier === "likely" && <p role="note">{t.likelyCareful}</p>}
        <ProvenanceChain
          anchor={anchor}
          anchorText={spanText(spans[0])}
          chain={chain}
          onAnchor={() => spans[0] && onSelect({ kind: "span", id: spans[0] })}
        />
        {impl && <p>{t.shownAs(`${anchor} (${i.display})`, i.display)}</p>}
        {i.status === "proposed" && i.change_id ? (
          <div style={{ display: "flex", gap: 8 }}>
            <Button variant="primary" disabled={disabled} onClick={() => decide(i.change_id as string, "accepted")}>
              {strings.rewrite.review.accept}
            </Button>
            <Button disabled={disabled} onClick={() => decide(i.change_id as string, "rejected")}>
              {strings.rewrite.review.reject}
            </Button>
          </div>
        ) : (
          <span>{i.status === "accepted" ? t.decisionAccepted : t.decisionRejected}</span>
        )}
      </li>
    );
  };
  return (
    <section aria-label={t.impliedTitle}>
      <h2 style={{ fontSize: 18 }}>{t.impliedTitle}</h2>
      <p>{t.impliedIntro}</p>
      {proposed.length > 0 && (
        <Button disabled={disabled} onClick={acceptAll}>
          {t.acceptAllImplied(proposed.length)}
        </Button>
      )}
      <ul style={{ padding: 0 }}>{rewrite.implied.filter((i) => i.status !== "rejected").map(card)}</ul>
    </section>
  );
}
