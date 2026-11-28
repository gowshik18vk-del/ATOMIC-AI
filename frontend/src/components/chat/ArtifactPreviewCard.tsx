import { useMemo, useState } from "react";
import {
  AppWindow,
  Code2,
  Eye,
  Gamepad2,
  Globe,
  Maximize2,
  RotateCw,
  Sparkles,
} from "lucide-react";
import { buildSandboxedSrcDoc, getSandboxPermissions } from "../../lib/artifact-sandbox";
import type { ArtifactItem } from "../../types/api";
import { Badge } from "../ui/Badge";
import { ArtifactCodeViewer } from "./ArtifactCodeViewer";
import { ArtifactFullscreenModal } from "./ArtifactFullscreenModal";

interface ArtifactLoadingCardProps {
  projectType: "website" | "game" | "application";
  stage: string;
}

export function ArtifactLoadingCard({ projectType, stage }: ArtifactLoadingCardProps) {
  const headline =
    projectType === "game"
      ? "Creating your game..."
      : projectType === "application"
        ? "Building your application..."
        : "Building your website...";

  return (
    <div
      className="my-3 overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] shadow-xs"
      role="status"
      aria-live="polite"
    >
      <div className="flex items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-4 py-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[var(--accent-soft)] text-[var(--accent-text)]">
            <Sparkles className="h-4 w-4 animate-pulse" />
          </div>
          <div>
            <div className="text-sm font-medium text-[var(--text-primary)]">{headline}</div>
            <div className="text-xs text-[var(--text-muted)]">{stage}</div>
          </div>
        </div>
        <Badge variant="accent">ATOMIC AI</Badge>
      </div>

      <div className="space-y-3 p-4">
        <div className="atomic-shimmer-bar h-9 w-full rounded-xl bg-[var(--bg-secondary)]" />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="atomic-shimmer-bar h-28 rounded-xl bg-[var(--bg-secondary)] sm:col-span-2" />
          <div className="atomic-shimmer-bar h-28 rounded-xl bg-[var(--bg-secondary)]" />
        </div>
        <div className="atomic-shimmer-bar h-24 w-full rounded-xl bg-[var(--bg-secondary)]" />
      </div>
    </div>
  );
}

interface ArtifactPreviewCardProps {
  artifact: ArtifactItem;
}

export function ArtifactPreviewCard({ artifact }: ArtifactPreviewCardProps) {
  const [mode, setMode] = useState<"preview" | "code">("preview");
  const [fullscreen, setFullscreen] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  const srcDoc = useMemo(() => buildSandboxedSrcDoc(artifact), [artifact]);
  const sandboxPerms = useMemo(() => getSandboxPermissions(srcDoc), [srcDoc]);

  const TypeIcon =
    artifact.project_type === "game"
      ? Gamepad2
      : artifact.project_type === "application"
        ? AppWindow
        : Globe;

  return (
    <>
      <div className="my-3 overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] shadow-xs">
        {/* Preview Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3.5 py-2.5">
          <button
            type="button"
            onClick={() => setFullscreen(true)}
            className="flex min-w-0 flex-1 items-center gap-2.5 text-left cursor-pointer group"
            title="Open full-screen preview"
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--accent-soft)] text-[var(--accent-text)]">
              <TypeIcon className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="truncate text-sm font-semibold text-[var(--text-primary)] group-hover:text-[var(--accent)] transition-colors">
                  {artifact.title}
                </span>
                <Badge variant="neutral" className="hidden sm:inline-flex capitalize">
                  {artifact.project_type}
                </Badge>
                {artifact.revision > 1 && (
                  <Badge variant="accent">v{artifact.revision}</Badge>
                )}
              </div>
              {artifact.description && (
                <p className="truncate text-xs text-[var(--text-muted)]">
                  {artifact.description}
                </p>
              )}
            </div>
          </button>

          <div className="flex items-center gap-1.5">
            <div className="inline-flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-0.5">
              <button
                type="button"
                onClick={() => setMode("preview")}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                  mode === "preview"
                    ? "bg-[var(--accent-soft)] text-[var(--accent-text)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                <Eye className="h-3.5 w-3.5" />
                <span>Preview</span>
              </button>
              <button
                type="button"
                onClick={() => setMode("code")}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                  mode === "code"
                    ? "bg-[var(--accent-soft)] text-[var(--accent-text)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                <Code2 className="h-3.5 w-3.5" />
                <span>Code</span>
              </button>
            </div>

            <button
              type="button"
              onClick={() => {
                setMode("preview");
                setReloadKey((k) => k + 1);
              }}
              title="Refresh preview"
              aria-label="Refresh preview"
              className="inline-flex h-7 w-7 items-center justify-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <RotateCw className="h-3.5 w-3.5" />
            </button>

            <button
              type="button"
              onClick={() => setFullscreen(true)}
              className="inline-flex h-7 items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
              aria-label="Open full screen"
            >
              <Maximize2 className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Open Full Screen</span>
            </button>
          </div>
        </div>

        {/* Interactive Body */}
        {mode === "preview" ? (
          <div className="relative w-full bg-white">
            <iframe
              key={reloadKey}
              title={artifact.title}
              srcDoc={srcDoc}
              sandbox={sandboxPerms}
              className="h-[440px] w-full border-0 bg-white sm:h-[480px]"
            />
          </div>
        ) : (
          <ArtifactCodeViewer artifact={artifact} />
        )}
      </div>

      {fullscreen && (
        <ArtifactFullscreenModal
          artifact={artifact}
          initialMode={mode}
          onClose={() => setFullscreen(false)}
        />
      )}
    </>
  );
}
