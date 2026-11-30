import { useEffect, useMemo, useState } from "react";
import { AppWindow, Code2, Eye, Gamepad2, Globe, Image as ImageIcon, RotateCw, Video, X } from "lucide-react";
import { buildSandboxedSrcDoc, getSandboxPermissions } from "../../lib/artifact-sandbox";
import type { ArtifactItem } from "../../types/api";
import { Badge } from "../ui/Badge";
import { ArtifactCodeViewer } from "./ArtifactCodeViewer";
import { parseImageArtifact, parseVideoArtifact } from "./ArtifactPreviewCard";

interface ArtifactFullscreenModalProps {
  artifact: ArtifactItem;
  initialMode?: "preview" | "code";
  onClose: () => void;
}

export function ArtifactFullscreenModal({
  artifact,
  initialMode = "preview",
  onClose,
}: ArtifactFullscreenModalProps) {
  const [mode, setMode] = useState<"preview" | "code">(initialMode);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const imageMeta = useMemo(() => parseImageArtifact(artifact), [artifact]);
  const videoMeta = useMemo(() => parseVideoArtifact(artifact), [artifact]);
  const isMedia = Boolean(imageMeta || videoMeta);
  const srcDoc = useMemo(
    () => (isMedia ? "" : buildSandboxedSrcDoc(artifact)),
    [artifact, isMedia]
  );
  const sandboxPerms = useMemo(
    () => (isMedia ? "" : getSandboxPermissions(srcDoc)),
    [srcDoc, isMedia]
  );

  const TypeIcon =
    artifact.project_type === "video"
      ? Video
      : artifact.project_type === "image"
        ? ImageIcon
        : artifact.project_type === "game"
          ? Gamepad2
          : artifact.project_type === "application"
            ? AppWindow
            : Globe;

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-[var(--bg-primary)]"
      role="dialog"
      aria-modal="true"
      aria-label={`${artifact.title} full-screen preview`}
    >
      {/* Top Workspace Toolbar */}
      <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-4 sm:px-6">
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--accent-soft)] text-[var(--accent-text)]">
            <TypeIcon className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h2 className="truncate text-sm font-semibold text-[var(--text-primary)]">
                {artifact.title}
              </h2>
              <Badge variant="neutral" className="hidden sm:inline-flex capitalize">
                {artifact.project_type}
              </Badge>
              {artifact.revision > 1 && (
                <Badge variant="accent" className="hidden sm:inline-flex">
                  v{artifact.revision}
                </Badge>
              )}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {!isMedia && (
            <>
              <div className="inline-flex rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-0.5">
                <button
                  type="button"
                  onClick={() => setMode("preview")}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                    mode === "preview"
                      ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] shadow-xs"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  <Eye className="h-3.5 w-3.5" />
                  <span>Preview</span>
                </button>
                <button
                  type="button"
                  onClick={() => setMode("code")}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                    mode === "code"
                      ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] shadow-xs"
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
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
              >
                <RotateCw className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Refresh</span>
              </button>
            </>
          )}

          <button
            type="button"
            onClick={onClose}
            title="Close full-screen preview (Esc)"
            aria-label="Close full-screen preview"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
          >
            <X className="h-4 w-4" />
            <span className="hidden sm:inline">Close</span>
          </button>
        </div>
      </header>

      {/* Main Content */}
      <div className="min-h-0 flex-1 overflow-hidden">
        {videoMeta ? (
          <div className="flex h-full w-full flex-col items-center justify-center bg-black p-6">
            <video
              src={videoMeta.src}
              controls
              autoPlay
              loop
              playsInline
              className="max-h-full max-w-full rounded-xl object-contain shadow-2xl"
            />
            <div className="mt-3 text-xs text-white/70">
              {videoMeta.prompt || artifact.title}
              {videoMeta.model ? ` · ${videoMeta.model}` : ""}
            </div>
          </div>
        ) : imageMeta ? (
          <div className="flex h-full w-full flex-col items-center justify-center bg-[var(--bg-primary)] p-6">
            <img
              src={imageMeta.src}
              alt={imageMeta.prompt || artifact.title}
              className="max-h-full max-w-full rounded-xl border border-[var(--border-subtle)] object-contain shadow-lg"
            />
            <div className="mt-3 text-xs text-[var(--text-muted)]">
              {imageMeta.dimensions} ({imageMeta.aspect_ratio})
              {imageMeta.model ? ` · ${imageMeta.model}` : ""}
            </div>
          </div>
        ) : mode === "preview" ? (
          <iframe
            key={reloadKey}
            title={artifact.title}
            srcDoc={srcDoc}
            sandbox={sandboxPerms}
            className="h-full w-full border-0 bg-white"
          />
        ) : (
          <ArtifactCodeViewer artifact={artifact} maxHeightClass="flex-1 h-full" />
        )}
      </div>
    </div>
  );
}
