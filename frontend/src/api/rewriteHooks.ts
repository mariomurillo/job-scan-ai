import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError } from "./client";
import {
  addUserFact,
  applyRewrite,
  createRewrite,
  deleteRewrite,
  deleteLocation,
  deleteUserFact,
  putLocation,
  setFactsLimit,
  exportRewrite,
  getEligibility,
  getRewrite,
  listRewrites,
  patchRewrite,
  previewUserFactContext,
  regenerateRewrite,
  saveBlob,
} from "./rewrites";
import type { FactContextPreviewIn } from "./rewrites";
import type { ExportFormat, PatchBody, Rewrite, RewriteOptions, UserFactIn, UserLocationIn } from "./rewriteTypes";

const noRetry4xx = (count: number, err: unknown) => !(err instanceof ApiError && err.status < 500) && count < 3;

export function useRewriteEligibility(scanId: string | undefined) {
  return useQuery({
    queryKey: ["rewrite-eligibility", scanId],
    queryFn: () => getEligibility(scanId as string),
    enabled: !!scanId,
    retry: noRetry4xx,
  });
}

export function useScanRewrites(scanId: string | undefined) {
  return useQuery({
    queryKey: ["scan-rewrites", scanId],
    queryFn: () => listRewrites(scanId as string),
    enabled: !!scanId,
    retry: noRetry4xx,
  });
}

export function useRewrite(rid: string | undefined) {
  return useQuery({
    queryKey: ["rewrite", rid],
    queryFn: () => getRewrite(rid as string),
    enabled: !!rid,
    retry: noRetry4xx,
  });
}

export function useCreateRewrite(scanId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { options: Partial<RewriteOptions>; useLlm?: boolean }) =>
      createRewrite(scanId, v.options, v.useLlm ?? false),
    retry: false,
    onSuccess: (rw) => {
      qc.setQueryData(["rewrite", rw.id], rw);
      void qc.invalidateQueries({ queryKey: ["scan-rewrites", scanId] });
    },
  });
}

/** Optimistic decisions; reverted when the server refuses (e.g. decision_conflict). */
export function usePatchRewrite(rid: string) {
  const qc = useQueryClient();
  const key = ["rewrite", rid];
  return useMutation({
    mutationFn: (body: PatchBody) => patchRewrite(rid, body),
    retry: false,
    onMutate: async (body) => {
      await qc.cancelQueries({ queryKey: key });
      const prev = qc.getQueryData<Rewrite>(key);
      if (prev) {
        const set = new Map((body.decisions ?? []).map((d) => [d.change_id, d.decision]));
        const all = body.reject_all ? "rejected" : body.accept_all ? "accepted" : null;
        qc.setQueryData<Rewrite>(key, {
          ...prev,
          changes: prev.changes.map((c) => {
            const d = set.get(c.id) ?? (all && c.decision === "pending" ? all : null);
            return d ? { ...c, decision: d } : c;
          }),
        });
      }
      return { prev };
    },
    onError: (_e, _b, ctx) => {
      if (ctx?.prev) qc.setQueryData(key, ctx.prev);
    },
    onSuccess: (rw) => qc.setQueryData(key, rw),
  });
}

export function useRegenerateRewrite(rid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => regenerateRewrite(rid),
    retry: false,
    onSuccess: (rw) => qc.setQueryData(["rewrite", rid], rw),
  });
}

export function useApplyRewrite(rid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => applyRewrite(rid),
    retry: false,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["scans"] });
      void qc.invalidateQueries({ queryKey: ["rewrite", rid] });
      void qc.invalidateQueries({ queryKey: ["scan-rewrites"] });
    },
  });
}

export function useDeleteRewrite(rid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => deleteRewrite(rid),
    retry: false,
    onSuccess: () => {
      qc.removeQueries({ queryKey: ["rewrite", rid] });
      void qc.invalidateQueries({ queryKey: ["scan-rewrites"] });
    },
  });
}

export function useAddUserFact(rid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: UserFactIn) => addUserFact(rid, body),
    retry: false,
    onSuccess: (rw) => qc.setQueryData(["rewrite", rid], rw),
  });
}

/** Computes the redacted context that would be shared; this never saves a fact. */
export function usePreviewUserFactContext(rid: string) {
  return useMutation({
    mutationFn: (body: FactContextPreviewIn) => previewUserFactContext(rid, body),
    retry: false,
  });
}

export function useDeleteUserFact(rid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (fid: string) => deleteUserFact(rid, fid),
    retry: false,
    onSuccess: (rw) => qc.setQueryData(["rewrite", rid], rw),
  });
}

export function useSetFactsLimit(rid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (n: number) => setFactsLimit(rid, n),
    retry: false,
    onSuccess: (rw) => qc.setQueryData(["rewrite", rid], rw),
  });
}

export function useExportRewrite(rid: string) {
  return useMutation({
    mutationFn: async (format: ExportFormat) => {
      const file = await exportRewrite(rid, format);
      saveBlob(file);
      return file;
    },
    retry: false,
  });
}

export function useSetLocation(rid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: UserLocationIn) => putLocation(rid, body),
    retry: false,
    onSuccess: (rw) => qc.setQueryData(["rewrite", rid], rw),
  });
}

export function useDeleteLocation(rid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => deleteLocation(rid),
    retry: false,
    onSuccess: (rw) => qc.setQueryData(["rewrite", rid], rw),
  });
}
