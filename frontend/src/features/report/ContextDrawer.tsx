import { useEffect, useRef, useState } from "react";
import type { SkillMatch } from "../../api/types";
import Button from "../../components/Button";
import { strings } from "../../strings";
import HighlightedText from "./HighlightedText";
import { buildSegments } from "./highlight";
import styles from "./ContextDrawer.module.css";

type Props = { skill: SkillMatch; resumeText: string; jobText: string; onClose: () => void };
type Tab = "resume" | "job";

const FOCUSABLE = 'button, [href], select, input, textarea, [tabindex]:not([tabindex="-1"])';

export default function ContextDrawer({ skill, resumeText, jobText, onClose }: Props) {
  const t = strings.report;
  const [tab, setTab] = useState<Tab>("resume");
  const [idx, setIdx] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const opener = useRef<Element | null>(document.activeElement);

  const text = tab === "resume" ? resumeText : jobText;
  const spans = tab === "resume" ? skill.resume_spans : skill.jd_spans;
  const count = buildSegments(text, spans).filter((s) => s.highlighted).length;

  useEffect(() => {
    const el = opener.current;
    root.current?.querySelector<HTMLElement>(FOCUSABLE)?.focus();
    return () => (el as HTMLElement | null)?.focus?.();
  }, []);

  useEffect(() => {
    const m = root.current?.querySelectorAll("mark")[idx];
    m?.scrollIntoView?.({ block: "center" });
  }, [idx, tab]);

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      onClose();
      return;
    }
    if (e.key !== "Tab") return;
    const items = Array.from(root.current?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? []).filter((x) => !x.hasAttribute("disabled"));
    if (items.length === 0) return;
    const first = items[0]!;
    const last = items[items.length - 1]!;
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };

  const go = (d: number) => count > 0 && setIdx((i) => (i + d + count) % count);
  const pick = (x: Tab) => {
    setTab(x);
    setIdx(0);
  };

  return (
    <div className={styles.backdrop}>
      <div ref={root} role="dialog" aria-modal="true" aria-label={t.drawerTitle(skill.display)} className={styles.panel} onKeyDown={onKey}>
        <div className={styles.head}>
          <h2 style={{ margin: 0, fontSize: 18 }}>{t.drawerTitle(skill.display)}</h2>
          <Button onClick={onClose}>{t.close}</Button>
        </div>
        <div role="tablist" className={styles.tabs}>
          {(["resume", "job"] as const).map((x) => (
            <button key={x} role="tab" type="button" aria-selected={tab === x} onClick={() => pick(x)} className={tab === x ? styles.active : undefined}>
              {x === "resume" ? t.tabResume : t.tabJob}
            </button>
          ))}
        </div>
        <div className={styles.nav}>
          <Button onClick={() => go(-1)} disabled={count === 0}>{t.prev}</Button>
          <Button onClick={() => go(1)} disabled={count === 0}>{t.next}</Button>
          <span aria-live="polite">{count === 0 ? t.noMatches : t.matchPosition(idx + 1, count)}</span>
        </div>
        <div role="tabpanel">
          <HighlightedText text={text} spans={spans} activeIndex={idx} />
        </div>
      </div>
    </div>
  );
}
