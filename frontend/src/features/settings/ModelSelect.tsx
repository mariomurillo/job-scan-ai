import { useEffect, useMemo, useRef, useState } from "react";
import { useProviderModels, useRefreshProviderModels } from "../../api/hooks";
import type { ModelOption, ModelTier } from "../../api/types";
import Button from "../../components/Button";
import { strings } from "../../strings";

export type ModelSelectProps = {
  id: string;
  providerId: string;
  value: string;
  defaultModel: string | null;
  disabled?: boolean;
  describedBy?: string;
  onChange: (value: string) => void;
};

const MODEL_RE = /^[A-Za-z0-9._:/@-]{1,100}$/;
const CUSTOM_SENTINEL = "__custom__";

const TIER_LABELS: Record<ModelTier, string> = {
  fast: "Fast",
  balanced: "Balanced",
  quality: "Quality",
};

function formatContext(ctx: number | null): string | null {
  if (!ctx || ctx <= 0) return null;
  if (ctx >= 1_000_000) {
    const m = ctx / 1_000_000;
    return `${Number.isInteger(m) ? m : m.toFixed(1)}M ctx`;
  }
  if (ctx >= 1_000) {
    return `${Math.round(ctx / 1_000)}K ctx`;
  }
  return `${ctx} ctx`;
}

export default function ModelSelect({
  id,
  providerId,
  value,
  defaultModel,
  disabled = false,
  describedBy,
  onChange,
}: ModelSelectProps) {
  const { data } = useProviderModels(providerId);
  const refresh = useRefreshProviderModels();
  const models = data?.models ?? [];

  const [customMode, setCustomMode] = useState(false);
  const [didRefresh, setDidRefresh] = useState(false);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState(value);
  const [activeIndex, setActiveIndex] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);

  const useCombobox = !customMode && (providerId === "openrouter" || models.length > 15);
  const useGroupedSelect = !customMode && models.length > 0 && !useCombobox;

  useEffect(() => {
    if (!open) setQuery(value);
  }, [value, open]);

  useEffect(() => {
    setCustomMode(false);
    setOpen(false);
    setDidRefresh(false);
    setActiveIndex(0);
  }, [providerId]);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [open]);

  const selectedOption: ModelOption | undefined = useMemo(
    () => models.find((m) => m.id === value),
    [models, value],
  );

  const recommended = useMemo(() => models.filter((m) => m.recommended), [models]);
  const other = useMemo(() => models.filter((m) => !m.recommended), [models]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return models;
    return models.filter(
      (m) => m.id.toLowerCase().includes(q) || m.label.toLowerCase().includes(q),
    );
  }, [models, query]);

  const trimmedQuery = query.trim();
  const hasExactMatch = models.some((m) => m.id === trimmedQuery);
  const showCustomOption =
    useCombobox && trimmedQuery.length > 0 && MODEL_RE.test(trimmedQuery) && !hasExactMatch;

  const comboOptions = useMemo(() => {
    const items: Array<{ id: string; label: string; isCustom: boolean; model?: ModelOption }> =
      filtered.map((m) => ({ id: m.id, label: m.label, isCustom: false, model: m }));
    if (showCustomOption) {
      items.push({ id: trimmedQuery, label: `Use custom ID: ${trimmedQuery}`, isCustom: true });
    }
    return items;
  }, [filtered, showCustomOption, trimmedQuery]);

  const selectComboOption = (optionId: string) => {
    onChange(optionId);
    setQuery(optionId);
    setOpen(false);
    setActiveIndex(0);
  };

  const handleComboKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (!open) {
        setOpen(true);
        setActiveIndex(0);
        return;
      }
      setActiveIndex((idx) => (comboOptions.length ? (idx + 1) % comboOptions.length : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) {
        setOpen(true);
        setActiveIndex(Math.max(comboOptions.length - 1, 0));
        return;
      }
      setActiveIndex((idx) =>
        comboOptions.length ? (idx - 1 + comboOptions.length) % comboOptions.length : 0,
      );
    } else if (e.key === "Enter") {
      if (open && comboOptions[activeIndex]) {
        e.preventDefault();
        selectComboOption(comboOptions[activeIndex].id);
      }
    } else if (e.key === "Escape") {
      if (open) {
        e.preventDefault();
        setOpen(false);
        setQuery(value);
      }
    }
  };

  const handleRefresh = () => {
    refresh.mutate(providerId, {
      onSuccess: () => setDidRefresh(true),
      onError: () => setDidRefresh(true),
    });
  };

  const invalidCustom = customMode && value.trim().length > 0 && !MODEL_RE.test(value.trim());
  const ctxLabel = selectedOption ? formatContext(selectedOption.context_length) : null;
  const listboxId = `${id}-listbox`;

  let statusMessage: string | null = null;
  if (data?.source === "curated_fallback" || data?.warning) {
    statusMessage = "Could not refresh; showing built-in list";
  } else if (didRefresh && data?.source === "live") {
    statusMessage = `Loaded ${models.length} models`;
  }

  return (
    <div style={{ display: "grid", gap: 6 }}>
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        {useCombobox ? (
          <div ref={containerRef} style={{ position: "relative", flex: "1 1 260px", minWidth: 200 }}>
            <input
              id={id}
              type="text"
              role="combobox"
              aria-autocomplete="list"
              aria-expanded={open}
              aria-controls={listboxId}
              aria-describedby={describedBy}
              disabled={disabled}
              value={query}
              onFocus={() => !disabled && setOpen(true)}
              onChange={(e) => {
                setQuery(e.target.value);
                setOpen(true);
                setActiveIndex(0);
              }}
              onKeyDown={handleComboKeyDown}
              style={{ width: "100%", padding: "8px 10px", boxSizing: "border-box" }}
            />
            {open && !disabled && comboOptions.length > 0 && (
              <ul
                id={listboxId}
                role="listbox"
                style={{
                  position: "absolute",
                  zIndex: 20,
                  left: 0,
                  right: 0,
                  top: "100%",
                  margin: "4px 0 0",
                  padding: 0,
                  listStyle: "none",
                  maxHeight: 240,
                  overflowY: "auto",
                  background: "var(--color-surface, #fff)",
                  border: "1px solid var(--color-border, #ccc)",
                  borderRadius: "var(--radius, 6px)",
                }}
              >
                {comboOptions.map((opt, idx) => (
                  <li
                    key={opt.isCustom ? `__custom__:${opt.id}` : opt.id}
                    role="option"
                    aria-selected={opt.id === value}
                    onMouseDown={(e) => e.preventDefault()}
                    onMouseEnter={() => setActiveIndex(idx)}
                    onClick={() => selectComboOption(opt.id)}
                    style={{
                      padding: "8px 10px",
                      cursor: "pointer",
                      background:
                        idx === activeIndex ? "var(--color-bg, #f0f4ff)" : "transparent",
                    }}
                  >
                    {opt.isCustom ? opt.label : `${opt.label} (${opt.id})`}
                  </li>
                ))}
              </ul>
            )}
          </div>
        ) : useGroupedSelect ? (
          <select
            id={id}
            value={value}
            disabled={disabled}
            aria-describedby={describedBy}
            onChange={(e) => {
              const next = e.target.value;
              if (next === CUSTOM_SENTINEL) {
                setCustomMode(true);
              } else {
                onChange(next);
              }
            }}
            style={{ flex: "1 1 260px", minWidth: 200, padding: "8px 10px" }}
          >
            {value && !selectedOption && (
              <option value={value}>{value} (current)</option>
            )}
            {recommended.length > 0 && (
              <optgroup label="Recommended">
                {recommended.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </optgroup>
            )}
            {other.length > 0 && (
              <optgroup label="Other models">
                {other.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </optgroup>
            )}
            <option value={CUSTOM_SENTINEL}>Custom model ID...</option>
          </select>
        ) : (
          <input
            id={id}
            type="text"
            value={value}
            disabled={disabled}
            aria-describedby={describedBy}
            onChange={(e) => onChange(e.target.value)}
            style={{ flex: "1 1 260px", minWidth: 200, padding: "8px 10px" }}
          />
        )}

        {customMode && models.length > 0 && !disabled && (
          <Button onClick={() => setCustomMode(false)}>Back to list</Button>
        )}

        {data?.supports_refresh && !disabled && (
          <Button busy={refresh.isPending} onClick={handleRefresh}>
            Refresh models
          </Button>
        )}

        {defaultModel && value !== defaultModel && !disabled && (
          <Button
            onClick={() => {
              setCustomMode(false);
              onChange(defaultModel);
            }}
          >
            {strings.settings.resetModel}
          </Button>
        )}
      </div>

      {invalidCustom && (
        <p role="alert" style={{ margin: 0, fontSize: "0.85em", color: "var(--color-fail, #b91c1c)" }}>
          Use 1–100 letters, digits, or . _ : / @ - characters.
        </p>
      )}

      {selectedOption && (
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", fontSize: "0.85em", color: "var(--color-muted, #555)" }}>
          <span>{TIER_LABELS[selectedOption.tier]}</span>
          {ctxLabel && <span>{ctxLabel}</span>}
          {selectedOption.is_reasoning && (
            <span>Reasoning model — may use more output tokens</span>
          )}
        </div>
      )}

      {statusMessage && (
        <p role="status" style={{ margin: 0, fontSize: "0.85em", color: "var(--color-muted, #555)" }}>
          {statusMessage}
        </p>
      )}
    </div>
  );
}
