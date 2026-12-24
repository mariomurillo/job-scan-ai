import { Link } from "react-router-dom";
import type { ScanSummary } from "../../api/types";
import Button from "../../components/Button";
import { strings } from "../../strings";
import LineageSparkline from "./LineageSparkline";
import StatusSelect from "./StatusSelect";

const BAND_COLOR = { low: "var(--color-fail)", medium: "var(--color-warn)", high: "var(--color-pass)" };

export default function ScanRow({ scan, onDelete }: { scan: ScanSummary; onDelete: (s: ScanSummary) => void }) {
  const title = scan.job_title ?? strings.history.untitled;
  return (
    <tr>
      <td>{new Date(scan.created_at).toLocaleDateString()}</td>
      <td>
        <Link to={`/scans/${scan.id}`}>{title}</Link>
      </td>
      <td>{scan.company ?? ""}</td>
      <td>{scan.resume_name}</td>
      <td>
        <span
          data-testid="band-badge"
          data-band={scan.band}
          style={{ color: "#fff", background: BAND_COLOR[scan.band], borderRadius: 12, padding: "2px 10px", fontWeight: 600 }}
        >
          {strings.history.bandLabel(scan.band, scan.match_rate)}
        </span>{" "}
        {scan.parent_scan_id && <LineageSparkline scanId={scan.id} />}
      </td>
      <td>
        <StatusSelect scanId={scan.id} value={scan.status} label={strings.history.statusFor(title)} />
      </td>
      <td style={{ whiteSpace: "nowrap" }}>
        <Link to={`/scans/${scan.id}`}>{strings.history.open}</Link>{" "}
        <Link to={`/?from=${scan.id}`}>{strings.history.rescan}</Link>{" "}
        <Button variant="danger" onClick={() => onDelete(scan)} aria-label={`${strings.history.delete} ${title}`}>
          {strings.history.delete}
        </Button>
      </td>
    </tr>
  );
}
