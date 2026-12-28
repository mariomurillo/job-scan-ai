import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, request } from "./client";
import { createResumeText, deleteResume, listResumes, uploadResumeFile } from "./resumes";
import { createScan, deleteScan, getScan, listScans, patchScan } from "./scans";
import { getLlmProviders, getLlmSettings, getProviderModels, putLlmSettings, testLlm } from "./settings";
import type { LlmSettings, Meta, ProviderModels, ScanListParams, ScanPatch } from "./types";

export const STALE_TIME = 30_000;

export function useMeta() {
  return useQuery({ queryKey: ["meta"], queryFn: () => request<Meta>("/meta"), staleTime: STALE_TIME });
}

export function useResumes() {
  return useQuery({ queryKey: ["resumes"], queryFn: listResumes, staleTime: STALE_TIME });
}

export function useScans(params: ScanListParams = {}) {
  return useQuery({ queryKey: ["scans", params], queryFn: () => listScans(params), staleTime: STALE_TIME });
}

export function useScan(id: string | null | undefined) {
  return useQuery({
    queryKey: ["scan", id],
    queryFn: () => getScan(id as string),
    enabled: !!id,
    staleTime: STALE_TIME,
    // Do not retry client errors (e.g. 404): the report would show "not found" only after backoff.
    retry: (count, err) => !(err instanceof ApiError && err.status < 500) && count < 3,
  });
}

export function useUploadResume() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: uploadResumeFile,
    retry: false,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["resumes"] }),
  });
}

export function useCreateResumeText() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { text: string; name?: string }) => createResumeText(v.text, v.name),
    retry: false,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["resumes"] }),
  });
}

export function useDeleteResume() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: deleteResume,
    retry: false,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["resumes"] });
      void qc.invalidateQueries({ queryKey: ["scans"] });
    },
  });
}

export function useCreateScan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: createScan,
    retry: false,
    onSuccess: (report) => {
      qc.setQueryData(["scan", report.id], report);
      void qc.invalidateQueries({ queryKey: ["scans"] });
    },
  });
}

export function usePatchScan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; body: ScanPatch }) => patchScan(v.id, v.body),
    retry: false,
    onSuccess: (report) => {
      qc.setQueryData(["scan", report.id], report);
      void qc.invalidateQueries({ queryKey: ["scans"] });
    },
  });
}

export function useDeleteScan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: deleteScan,
    retry: false,
    onSuccess: (_d, id) => {
      qc.removeQueries({ queryKey: ["scan", id] });
      void qc.invalidateQueries({ queryKey: ["scans"] });
    },
  });
}

export function useLlmProviders() {
  return useQuery({ queryKey: ["llm-providers"], queryFn: getLlmProviders, staleTime: STALE_TIME });
}

export function useLlmSettings() {
  return useQuery({ queryKey: ["llm-settings"], queryFn: getLlmSettings, staleTime: STALE_TIME });
}

export function useSaveLlmSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: putLlmSettings,
    retry: false,
    onSuccess: (res: LlmSettings) => {
      qc.setQueryData(["llm-settings"], res);
      void qc.invalidateQueries({ queryKey: ["meta"] });
      void qc.invalidateQueries({ queryKey: ["rewrite-eligibility"] });
    },
  });
}

export function useTestLlm() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: testLlm,
    retry: false,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["meta"] }),
  });
}

export function useProviderModels(provider: string) {
  return useQuery({
    queryKey: ["llm-provider-models", provider],
    queryFn: () => getProviderModels(provider, false),
    enabled: !!provider && provider !== "none",
    staleTime: STALE_TIME,
  });
}

export function useRefreshProviderModels() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (provider: string) => getProviderModels(provider, true),
    retry: false,
    onSuccess: (res: ProviderModels) => {
      qc.setQueryData(["llm-provider-models", res.provider], res);
    },
  });
}
