import { useState } from "react";
import type { Rewrite } from "../../api/rewriteTypes";
import { strings } from "../../strings";
import DraftPane from "./DraftPane";
import { highlightedSpanIds, itemsUsingSpan, type Selection } from "./provenance";
import SourcePane from "./SourcePane";
import styles from "./SideBySide.module.css";

export default function SideBySide({
  rewrite,
  selection,
  onSelect,
}: {
  rewrite: Rewrite;
  selection: Selection;
  onSelect: (s: Selection) => void;
}) {
  const t = strings.rewrite;
  const [tab, setTab] = useState<"source" | "draft">("draft");
  let announce = "";
  if (selection?.kind === "item") announce = t.sourceAnnounce(highlightedSpanIds(selection, rewrite.items).size);
  if (selection?.kind === "span") {
    const used = itemsUsingSpan(rewrite.items, selection.id).length;
    announce = used === 0 && rewrite.dropped.includes(selection.id) ? t.notUsed : t.usedAnnounce(used);
  }
  return (
    <div>
      <div role="tablist" aria-label={t.tabsLabel} className={styles.tabs}>
        {(["source", "draft"] as const).map((k) => (
          <button
            key={k}
            type="button"
            role="tab"
            id={`tab-${k}`}
            aria-selected={tab === k}
            aria-controls={`pane-${k}`}
            onClick={() => setTab(k)}
          >
            {k === "source" ? t.tabOriginal : t.tabTailored}
          </button>
        ))}
      </div>
      <div className={styles.grid}>
        <section id="pane-source" role="region" aria-label={t.sourceRegion} data-active={tab === "source"} className={styles.pane}>
          <SourcePane
            text={rewrite.source.text}
            spans={rewrite.source.spans}
            items={rewrite.items}
            dropped={rewrite.dropped}
            selection={selection}
            onSelect={onSelect}
          />
        </section>
        <section id="pane-draft" role="region" aria-label={t.draftRegion} data-active={tab === "draft"} className={styles.pane}>
          <DraftPane items={rewrite.items} selection={selection} onSelect={onSelect} />
        </section>
      </div>
      <p role="status" aria-live="polite" className={styles.announce}>
        {announce}
      </p>
    </div>
  );
}
