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
    expect(screen.getByText("Creating your game...")).toBeInTheDocument();
    expect(
      screen.getByText("Generating interactive HTML, CSS & JavaScript...")
    ).toBeInTheDocument();
    expect(screen.getByText("ATOMIC AI")).toBeInTheDocument();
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
});
