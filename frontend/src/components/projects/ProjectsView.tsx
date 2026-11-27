import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  FileText,
  FolderPlus,
  MessageSquarePlus,
  Pencil,
  Trash2,
  Upload,
} from "lucide-react";
import { useConversations } from "../../hooks/useConversations";
import { useProjects } from "../../hooks/useAppQueries";
import { apiClient } from "../../lib/api-client";
import { useAppStore } from "../../store/useAppStore";
import type { Project } from "../../types/api";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";

export function ProjectsView() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { setActiveProjectId } = useAppStore();
  const { data: projects = [], isLoading } = useProjects();

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newInstructions, setNewInstructions] = useState("");

  const activeProject: Project | undefined =
    projects.find((p) => p.id === selectedId) ?? projects[0];

  const { data: projectConversations = [] } = useConversations(
    activeProject ? { project_id: activeProject.id, archived: false } : undefined
  );

  const createProject = useMutation({
    mutationFn: apiClient.createProject,
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      setSelectedId(created.id);
      setCreating(false);
      setNewName("");
      setNewDesc("");
      setNewInstructions("");
    },
  });

  const updateProject = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Partial<Project> }) =>
      apiClient.updateProject(id, payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });

  const deleteProject = useMutation({
    mutationFn: apiClient.deleteProject,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      setSelectedId(null);
    },
  });

  const uploadFile = useMutation({
    mutationFn: ({
      projectId,
      filename,
      mime_type,
      content_text,
    }: {
      projectId: string;
      filename: string;
      mime_type: string;
      content_text: string;
    }) => apiClient.addProjectFile(projectId, { filename, mime_type, content_text }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });

  const deleteFile = useMutation({
    mutationFn: ({ projectId, fileId }: { projectId: string; fileId: string }) =>
      apiClient.deleteProjectFile(projectId, fileId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });

  const handleFileInput = async (files: FileList | null) => {
    if (!files || !activeProject) return;
    for (const file of Array.from(files)) {
      const content_text = await file.text();
      uploadFile.mutate({
        projectId: activeProject.id,
        filename: file.name,
        mime_type: file.type || "text/plain",
        content_text: content_text.slice(0, 200_000),
      });
    }
  };

  return (
    <div className="flex h-full flex-col overflow-y-auto p-6 sm:p-8">
      <div className="mx-auto w-full max-w-5xl">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--border-subtle)] pb-5">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Projects</h1>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Dedicated workspaces with isolated conversations, custom instructions, and project files.
            </p>
          </div>
          <Button variant="primary" onClick={() => setCreating(true)}>
            <FolderPlus className="h-4 w-4" />
            New Project
          </Button>
        </div>

        {creating && (
          <div className="mt-6 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-5 space-y-3">
            <h2 className="text-sm font-semibold">Create Project Workspace</h2>
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Project name (e.g., Backend Architecture)"
              className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-3 py-2 text-sm focus:border-[var(--accent)] focus:outline-none"
            />
            <input
              type="text"
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              placeholder="Short description"
              className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-3 py-2 text-sm focus:border-[var(--accent)] focus:outline-none"
            />
            <textarea
              rows={3}
              value={newInstructions}
              onChange={(e) => setNewInstructions(e.target.value)}
              placeholder="Project-specific system instructions..."
              className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-3 py-2 text-sm focus:border-[var(--accent)] focus:outline-none"
            />
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={() => setCreating(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                disabled={!newName.trim() || createProject.isPending}
                onClick={() =>
                  createProject.mutate({
                    name: newName,
                    description: newDesc,
                    instructions: newInstructions,
                  })
                }
              >
                Create
              </Button>
            </div>
          </div>
        )}

        <div className="mt-6 grid gap-6 lg:grid-cols-3">
          {/* Project List */}
          <div className="space-y-2">
            {isLoading && <p className="text-xs text-[var(--text-muted)]">Loading projects...</p>}
            {!isLoading && projects.length === 0 && (
              <div className="rounded-xl border border-dashed border-[var(--border-strong)] p-6 text-center text-xs text-[var(--text-muted)]">
                No projects yet. Create one to organize context and chats.
              </div>
            )}
            {projects.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => setSelectedId(p.id)}
                className={`w-full rounded-xl border p-3.5 text-left transition-colors cursor-pointer ${
                  activeProject?.id === p.id
                    ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                    : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] hover:bg-[var(--bg-hover)]"
                }`}
              >
                <div className="font-medium text-sm text-[var(--text-primary)]">{p.name}</div>
                {p.description && (
                  <p className="mt-0.5 line-clamp-2 text-xs text-[var(--text-secondary)]">
                    {p.description}
                  </p>
                )}
                <div className="mt-2 flex gap-2 text-[11px] text-[var(--text-muted)]">
                  <span>{p.conversation_count} chats</span>
                  <span>·</span>
                  <span>{p.file_count} files</span>
                </div>
              </button>
            ))}
          </div>

          {/* Active Project Workspace */}
          {activeProject && (
            <div className="lg:col-span-2 space-y-5 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold">{activeProject.name}</h2>
                  {activeProject.description && (
                    <p className="text-xs text-[var(--text-secondary)]">
                      {activeProject.description}
                    </p>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() => {
                      setActiveProjectId(activeProject.id);
                      navigate("/");
                    }}
                  >
                    <MessageSquarePlus className="h-3.5 w-3.5" />
                    New Chat in Project
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    title="Rename project"
                    onClick={() => {
                      const next = window.prompt("Rename project", activeProject.name);
                      if (next?.trim()) {
                        updateProject.mutate({
                          id: activeProject.id,
                          payload: { name: next.trim() },
                        });
                      }
                    }}
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    title="Delete project"
                    onClick={() => {
                      if (window.confirm(`Delete project "${activeProject.name}"?`)) {
                        deleteProject.mutate(activeProject.id);
                      }
                    }}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-[var(--danger)]" />
                  </Button>
                </div>
              </div>

              {/* Project Instructions */}
              <div>
                <label className="mb-1.5 block text-xs font-medium text-[var(--text-secondary)]">
                  Project Instructions
                </label>
                <textarea
                  key={activeProject.id}
                  rows={4}
                  defaultValue={activeProject.instructions}
                  onBlur={(e) => {
                    if (e.target.value !== activeProject.instructions) {
                      updateProject.mutate({
                        id: activeProject.id,
                        payload: { instructions: e.target.value },
                      });
                    }
                  }}
                  placeholder="Instructions automatically included in every conversation inside this project..."
                  className="w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-primary)] p-3 text-xs leading-5 focus:border-[var(--accent)] focus:outline-none"
                />
              </div>

              {/* Project Files */}
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-medium text-[var(--text-secondary)]">
                    Project Context Files
                  </span>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-2.5 py-1 text-xs hover:bg-[var(--bg-hover)]">
                    <Upload className="h-3.5 w-3.5" />
                    <span>Add Text/Code File</span>
                    <input
                      type="file"
                      multiple
                      accept=".txt,.md,.json,.py,.ts,.tsx,.js,.csv"
                      className="hidden"
                      onChange={(e) => {
                        handleFileInput(e.target.files);
                        e.target.value = "";
                      }}
                    />
                  </label>
                </div>
                {activeProject.files.length === 0 ? (
                  <p className="text-xs text-[var(--text-muted)]">
                    No files attached yet. Add reference docs or code snippets to ground chats in this project.
                  </p>
                ) : (
                  <div className="space-y-1.5">
                    {activeProject.files.map((file) => (
                      <div
                        key={file.id}
                        className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-3 py-2 text-xs"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <FileText className="h-3.5 w-3.5 shrink-0 text-[var(--accent)]" />
                          <span className="truncate font-medium">{file.filename}</span>
                          <Badge variant="neutral">{file.size_bytes} B</Badge>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            deleteFile.mutate({ projectId: activeProject.id, fileId: file.id })
                          }
                          className="text-[var(--text-muted)] hover:text-[var(--danger)] cursor-pointer"
                          aria-label={`Delete ${file.filename}`}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Project Conversations */}
              <div>
                <h3 className="mb-2 text-xs font-medium text-[var(--text-secondary)]">
                  Project Conversations
                </h3>
                {projectConversations.length === 0 ? (
                  <p className="text-xs text-[var(--text-muted)]">
                    No conversations in this project yet.
                  </p>
                ) : (
                  <div className="space-y-1.5">
                    {projectConversations.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => navigate(`/chat/${c.id}`)}
                        className="flex w-full items-center justify-between rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-3 py-2 text-left text-xs hover:bg-[var(--bg-hover)] cursor-pointer"
                      >
                        <span className="truncate font-medium">{c.title}</span>
                        <span className="text-[var(--text-muted)]">{c.message_count} msgs</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
