import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  ArtifactLoadingCard,
  ArtifactPreviewCard,
} from "../components/chat/ArtifactPreviewCard";
import type { ArtifactItem } from "../types/api";

const SAMPLE_ARTIFACT: ArtifactItem = {
  id: "art-1",
  conversation_id: "conv-1",
  message_id: "msg-1",
  title: "Working Calculator",
  description: "Interactive calculator app",
  project_type: "application",
  runtime_type: "html",
  entry_file: "index.html",
  files: [
    {
      path: "index.html",
      language: "html",
      content:
        "<!DOCTYPE html><html><head><title>Working Calculator</title></head><body><button id='btn'>7</button></body></html>",
    },
  ],
  revision: 1,
  parent_artifact_id: null,
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
};

describe("ArtifactPreviewCard & Loading State", () => {
  it("renders loading skeleton without fake percentages", () => {
    render(
      <ArtifactLoadingCard
        projectType="game"
        stage="Generating interactive HTML, CSS & JavaScript..."
      />
    );
    expect(screen.getByText("Building your game")).toBeInTheDocument();
    expect(
      screen.getAllByText("Generating interactive HTML, CSS & JavaScript...").length
    ).toBeGreaterThan(0);
    expect(screen.getByText("Designing")).toBeInTheDocument();
  });

  it("renders sandboxed iframe preview by default and hides source code until Code is clicked", () => {
    render(<ArtifactPreviewCard artifact={SAMPLE_ARTIFACT} />);

    // Preview iframe is rendered by default with strict sandbox (no allow-same-origin)
    const iframe = screen.getByTitle("Working Calculator") as HTMLIFrameElement;
    expect(iframe).toBeInTheDocument();
    expect(iframe.getAttribute("sandbox")).toBe("allow-scripts");
    expect(iframe.getAttribute("sandbox")).not.toContain("allow-same-origin");
    expect(iframe.getAttribute("srcdoc")).toContain("Content-Security-Policy");

    // Source code is NOT visible initially
    expect(screen.queryByText("Copy code")).not.toBeInTheDocument();

    // Clicking Code switches to code viewer with Copy & Download
    fireEvent.click(screen.getByRole("button", { name: /^code$/i }));
    expect(screen.getByText("Copy code")).toBeInTheDocument();
    expect(screen.getByText("Download")).toBeInTheDocument();
    expect(screen.getByText("index.html")).toBeInTheDocument();

    // Clicking Preview returns to the running iframe
    fireEvent.click(screen.getByRole("button", { name: /^preview$/i }));
    expect(screen.getByTitle("Working Calculator")).toBeInTheDocument();
  });

  it("opens full-screen workspace when clicking Open Full Screen and closes on Escape", () => {
    render(<ArtifactPreviewCard artifact={SAMPLE_ARTIFACT} />);

    fireEvent.click(screen.getByRole("button", { name: /open full screen/i }));
    const dialog = screen.getByRole("dialog", {
      name: /Working Calculator full-screen preview/i,
    });
    expect(dialog).toBeInTheDocument();

    // Escape closes full-screen mode
    fireEvent.keyDown(window, { key: "Escape" });
    expect(
      screen.queryByRole("dialog", {
        name: /Working Calculator full-screen preview/i,
      })
    ).not.toBeInTheDocument();
  });

  it("renders sized image loading card and generated image preview card", () => {
    const { rerender } = render(
      <ArtifactLoadingCard
        projectType="image"
        stage="Generating 1344 × 768 image..."
        aspectRatio="16:9"
        dimensions="1344 × 768"
      />
    );
    expect(screen.getByText("Generating your image...")).toBeInTheDocument();
    expect(screen.getByText("1344 × 768")).toBeInTheDocument();

    const imageArtifact: ArtifactItem = {
      ...SAMPLE_ARTIFACT,
      id: "art-img-1",
      title: "Cyberpunk Skyline",
      description: "1344 × 768 · black-forest-labs/flux-schnell",
      project_type: "image",
      runtime_type: "image",
      entry_file: "image.json",
      files: [
        {
          path: "image.json",
          language: "json",
          content: JSON.stringify({
            src: "https://replicate.delivery/pbxt/example.webp",
            aspect_ratio: "16:9",
            dimensions: "1344 × 768",
            model: "black-forest-labs/flux-schnell",
            prompt: "Cyberpunk skyline at night",
          }),
        },
      ],
    };

    rerender(<ArtifactPreviewCard artifact={imageArtifact} />);
    const img = screen.getByAltText("Cyberpunk skyline at night");
    expect(img).toHaveAttribute("src", "https://replicate.delivery/pbxt/example.webp");
    expect(screen.getByText("1344 × 768 (16:9)")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /download image/i })).toBeInTheDocument();
  });

  it("renders video loading card and generated video player artifact", () => {
    const { rerender } = render(
      <ArtifactLoadingCard
        projectType="video"
        stage="Simulating & rendering video with Minimax..."
      />
    );
    expect(screen.getByText("Generating your video...")).toBeInTheDocument();
    expect(screen.getAllByText(/rendering video with Minimax/i).length).toBeGreaterThan(0);

    const videoArtifact: ArtifactItem = {
      ...SAMPLE_ARTIFACT,
      id: "art-vid-1",
      title: "Eagle Soaring",
      description: "Video · minimax/video-01",
      project_type: "video",
      runtime_type: "video",
      entry_file: "video.json",
      files: [
        {
          path: "video.json",
          language: "json",
          content: JSON.stringify({
            src: "https://replicate.delivery/pbxt/example-video.mp4",
            model: "minimax/video-01",
            prompt: "Eagle soaring over misty mountains",
          }),
        },
      ],
    };

    rerender(<ArtifactPreviewCard artifact={videoArtifact} />);
    expect(screen.getByText("Eagle soaring over misty mountains")).toBeInTheDocument();
    expect(screen.getByText("minimax/video-01")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /download video/i })).toBeInTheDocument();
  });

  it("renders failed generation card with Retry button and Play/Restart + Export on game artifacts", () => {
    const onRetry = vi.fn();
    const { rerender } = render(
      <ArtifactLoadingCard
        projectType="website"
        status="failed"
        stage="Generation failed"
        errorMessage="The model did not produce a valid website preview."
        onRetry={onRetry}
      />
    );
    expect(screen.getByText("Website generation failed")).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
    const retryBtn = screen.getByRole("button", { name: /retry/i });
    fireEvent.click(retryBtn);
    expect(onRetry).toHaveBeenCalledTimes(1);

    const gameArtifact: ArtifactItem = {
      ...SAMPLE_ARTIFACT,
      id: "art-game-1",
      title: "2D Platformer",
      project_type: "game",
      files: [
        {
          path: "index.html",
          language: "html",
          content: "<!DOCTYPE html><html><body><canvas id='game'></canvas></body></html>",
        },
      ],
    };
    rerender(<ArtifactPreviewCard artifact={gameArtifact} />);
    expect(screen.getByText("Game ready")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /play or restart game/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /export project/i })).toBeInTheDocument();
  });
});
