import { useMemo, useState } from "react";
import {
  AppWindow,
  Code2,
  Download,
  Eye,
  Gamepad2,
  Globe,
  Image as ImageIcon,
  Maximize2,
  RotateCw,
  Sparkles,
  Video,
} from "lucide-react";
import { buildSandboxedSrcDoc, getSandboxPermissions } from "../../lib/artifact-sandbox";
import type { ArtifactItem } from "../../types/api";
import { Badge } from "../ui/Badge";
import { ArtifactCodeViewer } from "./ArtifactCodeViewer";
import { ArtifactFullscreenModal } from "./ArtifactFullscreenModal";

export interface ParsedImageArtifact {
  src: string;
  aspect_ratio: string;
  dimensions: string;
  model?: string;
  prompt?: string;
}

export interface ParsedVideoArtifact {
  src: string;
  model?: string;
  prompt?: string;
}

export function parseImageArtifact(artifact: ArtifactItem): ParsedImageArtifact | null {
  if (artifact.project_type !== "image") return null;
  const entry =
    artifact.files.find((f) => f.path === artifact.entry_file) ?? artifact.files[0];
  if (!entry?.content) return null;
  try {
    const parsed = JSON.parse(entry.content) as Partial<ParsedImageArtifact>;
    if (!parsed.src) return null;
    return {
      src: parsed.src,
      aspect_ratio: parsed.aspect_ratio || "1:1",
      dimensions: parsed.dimensions || "1024 × 1024",
      model: parsed.model,
      prompt: parsed.prompt,
    };
  } catch {
    return null;
  }
}

export function parseVideoArtifact(artifact: ArtifactItem): ParsedVideoArtifact | null {
  if (artifact.project_type !== "video") return null;
  const entry =
    artifact.files.find((f) => f.path === artifact.entry_file) ?? artifact.files[0];
  if (!entry?.content) return null;
  try {
    const parsed = JSON.parse(entry.content) as Partial<ParsedVideoArtifact>;
    if (!parsed.src) return null;
    return {
      src: parsed.src,
      model: parsed.model,
      prompt: parsed.prompt,
    };
  } catch {
    return null;
  }
}

function getAspectClass(aspectRatio?: string): string {
  switch (aspectRatio) {
    case "16:9":
      return "aspect-video max-w-xl";
    case "9:16":
      return "aspect-[9/16] max-w-xs";
    case "4:3":
      return "aspect-[4/3] max-w-lg";
    case "3:4":
      return "aspect-[3/4] max-w-sm";
    default:
      return "aspect-square max-w-md";
  }
}

interface ArtifactLoadingCardProps {
  projectType: "website" | "game" | "application" | "image" | "video";
  stage: string;
  aspectRatio?: string;
  dimensions?: string;
}

export function ArtifactLoadingCard({
  projectType,
  stage,
  aspectRatio,
  dimensions,
}: ArtifactLoadingCardProps) {
  const headline =
    projectType === "video"
      ? "Generating your video..."
      : projectType === "image"
        ? "Generating your image..."
        : projectType === "game"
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

      {projectType === "video" ? (
        <div className="p-4">
          <div className="atomic-shimmer-bar relative mx-auto flex aspect-video w-full max-w-xl flex-col items-center justify-center rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)]">
            <div className="relative flex h-14 w-14 items-center justify-center">
              <span className="absolute inset-0 rounded-full border-2 border-[var(--accent)]/25 border-t-[var(--accent)] animate-spin" />
              <span
                className="absolute inset-2 rounded-full border-2 border-[var(--accent)]/20 border-b-[var(--accent)] animate-spin"
                style={{ animationDirection: "reverse", animationDuration: "1.4s" }}
              />
              <Video className="h-5 w-5 text-[var(--accent)]" />
            </div>
            <div className="mt-3 text-xs font-medium text-[var(--text-secondary)]">
              Simulating & rendering video with Minimax...
            </div>
          </div>
        </div>
      ) : projectType === "image" ? (
        <div className="p-4">
          <div
            className={`atomic-shimmer-bar relative mx-auto flex w-full flex-col items-center justify-center rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] ${getAspectClass(aspectRatio)}`}
          >
            <div className="relative flex h-14 w-14 items-center justify-center">
              <span className="absolute inset-0 rounded-full border-2 border-[var(--accent)]/25 border-t-[var(--accent)] animate-spin" />
              <span
                className="absolute inset-2 rounded-full border-2 border-[var(--accent)]/20 border-b-[var(--accent)] animate-spin"
                style={{ animationDirection: "reverse", animationDuration: "1.4s" }}
              />
              <ImageIcon className="h-5 w-5 text-[var(--accent)]" />
            </div>
            <div className="mt-3 text-xs font-medium text-[var(--text-secondary)]">
              {dimensions || "1024 × 1024"}
            </div>
          </div>
        </div>
      ) : projectType === "game" ? (
        <div className="space-y-3 p-4">
          <div className="atomic-shimmer-bar flex h-44 flex-col items-center justify-center gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)]">
            <div className="flex items-center gap-3">
              <span className="h-4 w-4 rounded-full bg-[var(--accent)] animate-bounce" />
              <span className="h-4 w-4 rounded-sm bg-[var(--accent)]/80 animate-spin" />
              <span
                className="h-4 w-4 rounded-full bg-[var(--accent)]/60 animate-bounce"
                style={{ animationDelay: "150ms" }}
              />
            </div>
            <span className="text-xs text-[var(--text-muted)]">Assembling game loop & controls...</span>
          </div>
        </div>
      ) : (
        <div className="space-y-3 p-4">
          <div className="atomic-shimmer-bar h-9 w-full rounded-xl bg-[var(--bg-secondary)]" />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="atomic-shimmer-bar h-28 rounded-xl bg-[var(--bg-secondary)] sm:col-span-2" />
            <div className="atomic-shimmer-bar h-28 rounded-xl bg-[var(--bg-secondary)]" />
          </div>
          <div className="atomic-shimmer-bar h-24 w-full rounded-xl bg-[var(--bg-secondary)]" />
        </div>
      )}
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

  const handleDownloadImage = () => {
    if (!imageMeta) return;
    const a = document.createElement("a");
    a.href = imageMeta.src;
    a.download = `${artifact.title.toLowerCase().replace(/[^a-z0-9]+/g, "-") || "atomic-image"}.webp`;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.click();
  };

  const handleDownloadVideo = () => {
    if (!videoMeta) return;
    const a = document.createElement("a");
    a.href = videoMeta.src;
    a.download = `${artifact.title.toLowerCase().replace(/[^a-z0-9]+/g, "-") || "atomic-video"}.mp4`;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.click();
  };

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
                {imageMeta && (
                  <Badge variant="accent">{imageMeta.dimensions}</Badge>
                )}
                {videoMeta && (
                  <Badge variant="accent">Video</Badge>
                )}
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
            {videoMeta ? (
              <button
                type="button"
                onClick={handleDownloadVideo}
                className="inline-flex h-7 items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
                aria-label="Download video"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Download</span>
              </button>
            ) : imageMeta ? (
              <button
                type="button"
                onClick={handleDownloadImage}
                className="inline-flex h-7 items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
                aria-label="Download image"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Download</span>
              </button>
            ) : (
              <>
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
              </>
            )}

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
        {videoMeta ? (
          <div className="bg-[var(--bg-primary)] p-4">
            <div className="mx-auto max-w-2xl overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-black shadow-md">
              <video
                src={videoMeta.src}
                controls
                autoPlay
                loop
                playsInline
                className="w-full h-auto max-h-[500px] object-contain"
              />
            </div>
            <div className="mt-2.5 flex items-center justify-between text-xs text-[var(--text-muted)]">
              <span>{videoMeta.prompt || artifact.title}</span>
              {videoMeta.model && <span className="font-mono">{videoMeta.model}</span>}
            </div>
          </div>
        ) : imageMeta ? (
          <div className="bg-[var(--bg-primary)] p-4">
            <div
              className={`mx-auto overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] ${getAspectClass(imageMeta.aspect_ratio)}`}
            >
              <img
                src={imageMeta.src}
                alt={imageMeta.prompt || artifact.title}
                className="h-full w-full object-cover"
              />
            </div>
            <div className="mt-2.5 flex items-center justify-between text-xs text-[var(--text-muted)]">
              <span>{imageMeta.dimensions} ({imageMeta.aspect_ratio})</span>
              {imageMeta.model && <span className="font-mono">{imageMeta.model}</span>}
            </div>
          </div>
        ) : mode === "preview" ? (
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
