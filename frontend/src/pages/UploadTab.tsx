import { useState } from "react";
import Button from "../components/Button";
import FileDropzone from "../components/FileDropzone";
import { useUploadResume } from "../api/hooks";
import { ApiError } from "../api/client";
import type { ResumeOut } from "../api/types";
import { errorMessage, strings } from "../strings";

type Props = {
  maxBytes: number;
  disabled: boolean;
  resumeId: string | null;
  onUploaded: (id: string | null) => void;
  onError: (msg: string | null) => void;
};

export default function UploadTab({ maxBytes, disabled, resumeId, onUploaded, onError }: Props) {
  const upload = useUploadResume();
  const [resume, setResume] = useState<ResumeOut | null>(null);

  const handle = (file: File) => {
    onError(null);
    if (!/\.(pdf|docx)$/i.test(file.name)) {
      onError(strings.errors.clientBadExtension);
      return;
    }
    if (file.size > maxBytes) {
      onError(strings.errors.clientTooLarge(Math.round(maxBytes / 1024 / 1024)));
      return;
    }
    upload.mutate(file, {
      onSuccess: (r) => {
        setResume(r);
        onUploaded(r.id);
      },
      onError: (e) => {
        const err = e instanceof ApiError ? e : null;
        onError(errorMessage(err?.code ?? "network_error", err?.message));
      },
    });
  };

  if (resume && resumeId === resume.id) {
    return (
      <div style={{ display: "flex", gap: 12, alignItems: "center", justifyContent: "space-between" }}>
        <span>{strings.scan.fileSummary(resume.name, resume.page_count, resume.word_count)}</span>
        <Button
          disabled={disabled}
          onClick={() => {
            setResume(null);
            onUploaded(null);
          }}
        >
          {strings.common.remove}
        </Button>
      </div>
    );
  }
  return <FileDropzone onFile={handle} disabled={disabled} busy={upload.isPending} />;
}
