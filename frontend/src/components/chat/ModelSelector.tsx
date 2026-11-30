import { useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  ChevronDown,
  Cpu,
  Eye,
  Lock,
  RefreshCw,
  Search,
  Sparkles,
  Star,
  Wrench,
} from "lucide-react";
import { useModels, useRefreshModels } from "../../hooks/useModels";
import { useAuthStatus, usePreferences, useUpdatePreferences } from "../../hooks/useAppQueries";
import { useAppStore } from "../../store/useAppStore";
import { cn, formatContextLength } from "../../lib/utils";
import type { NormalizedModel } from "../../types/api";
import { Badge, Skeleton } from "../ui/Badge";

interface ModelSelectorProps {
  value: { provider_id: string; model_id: string };
  onChange: (next: { provider_id: string; model_id: string }) => void;
  disabled?: boolean;
}

const TASK_LABELS: Record<string, string> = {
  flagship: "Atomic AI · Free",
  coding: "Coding · 2x",
  deep_research: "Deep Research",
  speed: "Speed",
  image_generation: "Image · 150 cr",
  video_generation: "Video · 300 cr",
};

type ModelCategory = "Flagship" | "Image & Video" | "Coding & Reasoning" | "Fast & Lite" | "General & Multimodal";

const CATEGORY_ORDER: ModelCategory[] = [
  "Flagship",
  "Image & Video",
  "Coding & Reasoning",
  "Fast & Lite",
  "General & Multimodal",
];

export function isAtomicAiModel(model: NormalizedModel): boolean {
  return (
    model.model_name.trim().toLowerCase() === "atomic ai" ||
    model.model_id.toLowerCase() === "gemini-3-flash-preview"
  );
}

export function getModelCategory(model: NormalizedModel): ModelCategory {
  if (isAtomicAiModel(model)) {
    return "Flagship";
  }
  if (model.capabilities.image_generation || model.capabilities.video_generation) {
    return "Image & Video";
  }
  const combined = `${model.model_id} ${model.model_name}`;
  if (
    model.recommended_task === "coding" ||
    model.recommended_task === "deep_research" ||
    /(mistral-large|nemotron-3-ultra|nemotron-3-nano|nemotron-3\.5-super|deepseek-r1|qwen3|coder)/i.test(
      combined
    )
  ) {
    return "Coding & Reasoning";
  }
  if (
    model.recommended_task === "speed" ||
    /(flash|lite|bolt|lightning|mini|1\.7b|xs)/i.test(combined)
  ) {
    return "Fast & Lite";
  }
  if (model.capabilities.reasoning) {
    return "Coding & Reasoning";
  }
  return "General & Multimodal";
}

export function ModelSelector({ value, onChange, disabled }: ModelSelectorProps) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);

  const { data: catalogue, isLoading, isError, refetch } = useModels();
  const refreshMutation = useRefreshModels();
  const { data: prefs } = usePreferences();
  const { data: auth } = useAuthStatus();
  const updatePrefs = useUpdatePreferences();
  const setAuthModalOpen = useAppStore((s) => s.setAuthModalOpen);

  const isGuest = auth?.auth_provider === "guest";

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    if (open) document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [open]);

  const freeModels = useMemo(() => {
    const seen = new Set<string>();
    const result: NormalizedModel[] = [];
    for (const m of catalogue?.models ?? []) {
      if (!m.free_tier_eligible) continue;
      const nameKey = m.model_name.trim().toLowerCase();
      if (seen.has(nameKey)) continue;
      seen.add(nameKey);
      result.push(m);
    }
    return result;
  }, [catalogue]);

  const activeModel = useMemo(() => {
    if (value.provider_id === "auto" || value.model_id === "auto") return null;
    return (
      freeModels.find(
        (m) => m.provider_id === value.provider_id && m.model_id === value.model_id
      ) ?? null
    );
  }, [freeModels, value]);

  const filteredModels = useMemo(() => {
    const q = search.trim().toLowerCase();
    return freeModels.filter((m) => {
      if (!q) return true;
      const category = getModelCategory(m).toLowerCase();
      return (
        m.model_name.toLowerCase().includes(q) ||
        category.includes(q) ||
        (m.recommended_task && m.recommended_task.toLowerCase().includes(q))
      );
    });
  }, [freeModels, search]);

  const categorizedGroups = useMemo(() => {
    const buckets: Record<ModelCategory, NormalizedModel[]> = {
      Flagship: [],
      "Image & Video": [],
      "Coding & Reasoning": [],
      "Fast & Lite": [],
      "General & Multimodal": [],
    };
    for (const m of filteredModels) {
      buckets[getModelCategory(m)].push(m);
    }
    return CATEGORY_ORDER.map((category) => ({
      category,
      models: buckets[category].sort((a, b) => a.model_name.localeCompare(b.model_name)),
    })).filter((g) => g.models.length > 0);
  }, [filteredModels]);

  const buttonLabel =
    value.model_id === "auto"
      ? "Auto (Free)"
      : activeModel?.model_name ?? value.model_id;

  const handleSelect = (provider_id: string, model_id: string, locked = false) => {
    if (locked) {
      setOpen(false);
      setAuthModalOpen(true);
      return;
    }
    onChange({ provider_id, model_id });
    setOpen(false);
  };

  const handleSetDefault = (e: React.MouseEvent, provider_id: string, model_id: string) => {
    e.stopPropagation();
    updatePrefs.mutate({ default_provider: provider_id, default_model: model_id });
  };

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        disabled={disabled}
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label="Select AI model"
        className={cn(
          "inline-flex items-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer disabled:opacity-50"
        )}
      >
        {value.model_id === "auto" ? (
          <Sparkles className="h-3.5 w-3.5 text-[var(--accent)]" />
        ) : (
          <Cpu className="h-3.5 w-3.5 text-[var(--text-secondary)]" />
        )}
        <span className="max-w-[160px] truncate sm:max-w-[220px]">{buttonLabel}</span>
        <ChevronDown className="h-3.5 w-3.5 text-[var(--text-muted)]" />
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Model catalogue"
          className="absolute bottom-full left-0 z-50 mb-2 w-[330px] sm:w-[420px] rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] shadow-lg"
        >
          <div className="flex items-center gap-2 border-b border-[var(--border-subtle)] p-2.5">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[var(--text-muted)]" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search free models..."
                autoFocus
                className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] py-1.5 pl-8 pr-3 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
              />
            </div>
            <button
              type="button"
              onClick={() => refreshMutation.mutate()}
              disabled={refreshMutation.isPending}
              title="Refresh verified working models"
              aria-label="Refresh model catalogue"
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border-subtle)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <RefreshCw
                className={cn("h-3.5 w-3.5", refreshMutation.isPending && "animate-spin")}
              />
            </button>
          </div>

          <div className="max-h-[340px] overflow-y-auto p-1.5">
            <div
              onClick={() => handleSelect("auto", "auto")}
              role="option"
              aria-selected={value.model_id === "auto"}
              className={cn(
                "flex items-start justify-between gap-2 rounded-lg p-2.5 text-left transition-colors cursor-pointer",
                value.model_id === "auto"
                  ? "bg-[var(--accent-soft)]"
                  : "hover:bg-[var(--bg-hover)]"
              )}
            >
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <Sparkles className="h-3.5 w-3.5 text-[var(--accent)]" />
                  <span className="text-xs font-semibold text-[var(--text-primary)]">
                    Auto
                  </span>
                  <Badge variant="success">Smart Free</Badge>
                </div>
                <p className="mt-0.5 text-[11px] text-[var(--text-secondary)]">
                  Automatically picks the best working model for your task and effort mode.
                </p>
              </div>
              {value.model_id === "auto" && (
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent)]" />
              )}
            </div>

            {isLoading && (
              <div className="space-y-2 p-2">
                <Skeleton className="h-11 w-full" />
                <Skeleton className="h-11 w-full" />
                <Skeleton className="h-11 w-full" />
              </div>
            )}

            {isError && (
              <div className="p-4 text-center text-xs text-[var(--text-secondary)]">
                <p>Could not load available models.</p>
                <button
                  type="button"
                  onClick={() => refetch()}
                  className="mt-2 text-[var(--accent)] underline cursor-pointer"
                >
                  Retry
                </button>
              </div>
            )}

            {!isLoading && !isError && freeModels.length === 0 && (
              <div className="p-4 text-center text-xs text-[var(--text-secondary)]">
                No verified working free models are currently available.
              </div>
            )}

            {categorizedGroups.map((group) => (
              <div key={group.category} className="mt-1.5">
                <div className="flex items-center justify-between px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  <span>{group.category}</span>
                  <span>{group.models.length}</span>
                </div>
                {group.models.map((m) => {
                  const locked = isGuest && !isAtomicAiModel(m);
                  return (
                    <ModelRow
                      key={`${m.provider_id}-${m.model_id}`}
                      model={m}
                      selected={
                        value.provider_id === m.provider_id && value.model_id === m.model_id
                      }
                      isDefault={
                        prefs?.default_provider === m.provider_id &&
                        prefs?.default_model === m.model_id
                      }
                      locked={locked}
                      onSelect={() => handleSelect(m.provider_id, m.model_id, locked)}
                      onSetDefault={(e) => handleSetDefault(e, m.provider_id, m.model_id)}
                    />
                  );
                })}
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between border-t border-[var(--border-subtle)] px-3 py-1.5 text-[11px] text-[var(--text-muted)]">
            {isGuest ? (
              <span className="flex items-center gap-1.5">
                <span>Guest: Atomic AI free ·</span>
                <button
                  type="button"
                  onClick={() => {
                    setOpen(false);
                    setAuthModalOpen(true);
                  }}
                  className="font-medium text-[var(--accent)] hover:underline cursor-pointer"
                >
                  Sign in for all models
                </button>
              </span>
            ) : (
              <span>5,000 cr/day free · 10,000 cr/day w/ referral</span>
            )}
            <span>{freeModels.length} models</span>
          </div>
        </div>
      )}
    </div>
  );
}

function ModelRow({
  model,
  selected,
  isDefault,
  locked,
  onSelect,
  onSetDefault,
}: {
  model: NormalizedModel;
  selected: boolean;
  isDefault: boolean;
  locked: boolean;
  onSelect: () => void;
  onSetDefault: (e: React.MouseEvent) => void;
}) {
  const taskLabel = model.recommended_task ? TASK_LABELS[model.recommended_task] : null;
  return (
    <div
      onClick={onSelect}
      role="option"
      aria-selected={selected}
      className={cn(
        "group flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left transition-colors cursor-pointer",
        selected
          ? "bg-[var(--accent-soft)]"
          : locked
            ? "opacity-75 hover:bg-[var(--bg-hover)]"
            : "hover:bg-[var(--bg-hover)]"
      )}
    >
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="truncate text-xs font-medium text-[var(--text-primary)]">
            {model.model_name}
          </span>
          {locked ? (
            <Badge variant="neutral">
              <Lock className="h-2.5 w-2.5" />
              Sign in
            </Badge>
          ) : (
            <Badge
              variant={
                model.credit_cost === 0
                  ? "success"
                  : model.credit_multiplier >= 2
                  ? "accent"
                  : "neutral"
              }
            >
              {model.credit_cost === 0
                ? "Free · 0 cr"
                : `${model.credit_cost} cr${model.credit_multiplier >= 2 ? " · 2x" : ""}`}
            </Badge>
          )}
          {taskLabel && <Badge variant="success">{taskLabel}</Badge>}
          {model.context_length && (
            <Badge variant="neutral">{formatContextLength(model.context_length)}</Badge>
          )}
          {model.capabilities.image_input && (
            <span title="Supports image input" className="text-[var(--text-muted)]">
              <Eye className="h-3 w-3" />
            </span>
          )}
          {model.capabilities.tool_calling && (
            <span title="Supports tool calling" className="text-[var(--text-muted)]">
              <Wrench className="h-3 w-3" />
            </span>
          )}
        </div>
      </div>

      <div className="flex items-center gap-1 shrink-0">
        {!locked && (
          <button
            type="button"
            onClick={onSetDefault}
            title={isDefault ? "Default model" : "Set as default model"}
            aria-label="Set as default model"
            className={cn(
              "rounded p-1 hover:bg-[var(--bg-primary)] cursor-pointer",
              isDefault
                ? "text-[var(--accent)]"
                : "text-[var(--text-muted)] opacity-0 group-hover:opacity-100"
            )}
          >
            <Star className={cn("h-3.5 w-3.5", isDefault && "fill-current")} />
          </button>
        )}
        {selected && <Check className="h-4 w-4 text-[var(--accent)]" />}
      </div>
    </div>
  );
}
