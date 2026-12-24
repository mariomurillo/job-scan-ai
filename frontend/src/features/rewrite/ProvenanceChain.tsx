import type { ImplicationHop } from "../../api/rewriteTypes";
import { strings } from "../../strings";

interface Props {
  anchor: string;
  anchorText: string;
  chain: ImplicationHop[];
  onAnchor: () => void;
}

/** Ordered steps: original fragment -> anchor skill -> (implies + why -> next skill)... */
export default function ProvenanceChain({ anchor, anchorText, chain, onAnchor }: Props) {
  const t = strings.rewrite.review;
  return (
    <ol aria-label={t.impliedChain} style={{ paddingLeft: 20, margin: "6px 0" }}>
      <li>
        {t.impliedAnchor}:{" "}
        <button type="button" onClick={onAnchor} style={{ font: "inherit", cursor: "pointer" }}>
          {anchorText || anchor}
        </button>{" "}
        <strong>{anchor}</strong>
      </li>
      {chain.map((h, i) => (
        <li key={i}>
          {t.impliedImplies}: {h.why} <strong>{h.target}</strong>
        </li>
      ))}
    </ol>
  );
}
