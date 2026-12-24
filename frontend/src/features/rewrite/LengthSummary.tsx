import type { LengthInfo, PagesInfo } from "../../api/rewriteTypes";
import { strings } from "../../strings";

export default function LengthSummary({ length, pages }: { length: LengthInfo | null; pages: PagesInfo | null }) {
  const t = strings.rewrite.length;
  if (!length && !pages) return null;
  const wordMsg = length ? t.status[length.status] : "";
  const pageMsg = pages ? t.pagesStatus[pages.status] : "";
  return (
    <section aria-label={t.region} style={{ border: "1px solid var(--color-border)", borderRadius: "var(--radius)", padding: "var(--space-3) var(--space-4)", background: "var(--color-surface)" }}>
      {length && (
        <div data-testid="length-words">
          <p style={{ margin: "4px 0", fontSize: 18 }}>
            {t.words(length.words_before, length.words_after_accepted)} <small>{t.ideal(length.words_min, length.words_max)}</small>
            {length.words_after_all !== length.words_after_accepted && <small> {t.ifAll(length.words_after_all)}</small>}
          </p>
          {wordMsg && <p role="status" style={{ margin: "4px 0" }}>{wordMsg}{length.status === "too_short_info" && ` ${t.addFacts}`}</p>}
        </div>
      )}
      {pages && (
        <div data-testid="length-pages">
          <p style={{ margin: "4px 0", fontSize: 18 }}>
            {t.pages(pages.estimated_before, pages.estimated_after_accepted)}
            {pages.estimated_after_all !== pages.estimated_after_accepted && <small> {t.pagesIfAll(pages.estimated_after_all)}</small>}
          </p>
          <p style={{ margin: "4px 0", color: "var(--color-muted)" }}>
            {t.pagesNote}
            {pages.source_pages != null && ` ${t.sourcePages(pages.source_pages)}`}
          </p>
          {pageMsg && <p role="status" style={{ margin: "4px 0" }}>{pageMsg}</p>}
        </div>
      )}
    </section>
  );
}
