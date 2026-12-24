import type { SkillMatch } from "../../api/types";
import Button from "../../components/Button";
import StatusIcon from "../../components/StatusIcon";
import { strings } from "../../strings";

type Props = {
  skill: SkillMatch;
  onOpen: (s: SkillMatch) => void;
  onToggle: (s: SkillMatch) => void;
};

export default function SkillRow({ skill, onOpen, onToggle }: Props) {
  const t = strings.report;
  const missing = !skill.matched;
  return (
    <tr
      data-skill={skill.canonical}
      style={{
        background: missing && !skill.excluded ? "#fff5f5" : undefined,
        textDecoration: skill.excluded ? "line-through" : undefined,
        opacity: skill.excluded ? 0.6 : 1,
      }}
    >
      <td>
        <button
          type="button"
          onClick={() => onOpen(skill)}
          style={{ all: "unset", cursor: "pointer", color: "var(--color-primary)", textDecoration: "underline" }}
        >
          {skill.display}
        </button>
        {skill.match_type === "stem" && (
          <span style={{ marginLeft: 6, fontSize: 12, color: "var(--color-muted)" }}>{t.similar}</span>
        )}
      </td>
      <td>
        <StatusIcon status={skill.matched ? "pass" : "fail"} /> {skill.matched ? skill.resume_count : 0}
      </td>
      <td>{skill.jd_count}</td>
      <td>
        <Button
          style={{ padding: "2px 10px", textDecoration: "none" }}
          aria-label={skill.excluded ? t.restoreFor(skill.display) : t.excludeFor(skill.display)}
          onClick={() => onToggle(skill)}
        >
          {skill.excluded ? t.restore : t.exclude}
        </Button>
      </td>
    </tr>
  );
}
