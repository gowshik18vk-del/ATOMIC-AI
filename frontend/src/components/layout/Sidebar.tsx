import { useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  Archive,
  ArchiveRestore,
  Compass,
  FolderKanban,
  Menu,
  MessageSquarePlus,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Puzzle,
  Search,
  Settings,
  Star,
  Trash2,
  User,
} from "lucide-react";
import {
  useConversations,
  useDeleteConversation,
  useUpdateConversation,
} from "../../hooks/useConversations";
import { useAuthStatus } from "../../hooks/useAppQueries";
import { cn, groupConversationsByDate } from "../../lib/utils";
import { useAppStore } from "../../store/useAppStore";
import type { Conversation } from "../../types/api";

export function Sidebar() {
  const navigate = useNavigate();
  const location = useLocation();
  const {
    sidebarCollapsed,
    toggleSidebar,
    mobileSidebarOpen,
    setMobileSidebarOpen,
    setSearchOpen,
    setAuthModalOpen,
    setActiveProjectId,
  } = useAppStore();
  const { data: auth } = useAuthStatus();

  const [sectionTab, setSectionTab] = useState<"recent" | "starred" | "archived">("recent");
  const [menuOpenId, setMenuOpenId] = useState<string | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");

  const { data: activeChats = [] } = useConversations({ archived: false });
  const { data: archivedChats = [] } = useConversations({ archived: true });
  const updateConversation = useUpdateConversation();
  const deleteConversation = useDeleteConversation();

  const starredChats = activeChats.filter((c) => c.is_starred);
  const visibleChats =
    sectionTab === "recent"
      ? activeChats
      : sectionTab === "starred"
        ? starredChats
        : archivedChats;

  const grouped = groupConversationsByDate(visibleChats);

  const handleNewChat = () => {
    setActiveProjectId(null);
    setMobileSidebarOpen(false);
    navigate("/");
  };

  const startRename = (conv: Conversation) => {
    setMenuOpenId(null);
    setRenamingId(conv.id);
    setRenameValue(conv.title);
  };

  const commitRename = (id: string) => {
    if (renameValue.trim()) {
      updateConversation.mutate({ id, payload: { title: renameValue.trim() } });
    }
    setRenamingId(null);
  };

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    cn(
      "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors",
      isActive
        ? "bg-[var(--bg-hover)] font-medium text-[var(--text-primary)]"
        : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
    );

  const sidebarBody = (
    <aside
      aria-label="Primary navigation"
      className={cn(
        "flex h-full flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-secondary)] transition-all duration-200",
        sidebarCollapsed ? "w-16" : "w-68"
      )}
    >
      {/* Top Header */}
      <div className="flex h-12 items-center justify-between px-3">
        {!sidebarCollapsed && (
          <button
            type="button"
            onClick={handleNewChat}
            className="flex items-center gap-2 text-sm font-semibold tracking-tight text-[var(--text-primary)] cursor-pointer"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-md bg-[var(--accent)] text-xs font-bold text-white">
              A
            </span>
            <span>ATOMIC AI</span>
          </button>
        )}
        <button
          type="button"
          onClick={toggleSidebar}
          aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="hidden lg:inline-flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
        >
          {sidebarCollapsed ? (
            <PanelLeftOpen className="h-4 w-4" />
          ) : (
            <PanelLeftClose className="h-4 w-4" />
          )}
        </button>
      </div>

      {/* Primary Actions */}
      <div className="space-y-1 px-2.5 py-2">
        <button
          type="button"
          onClick={handleNewChat}
          className="flex w-full items-center gap-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-2 text-sm font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer"
        >
          <MessageSquarePlus className="h-4 w-4 shrink-0 text-[var(--accent)]" />
          {!sidebarCollapsed && <span>New Chat</span>}
        </button>

        <button
          type="button"
          onClick={() => setSearchOpen(true)}
          className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
        >
          <Search className="h-4 w-4 shrink-0" />
          {!sidebarCollapsed && (
            <span className="flex flex-1 items-center justify-between">
              <span>Search</span>
              <kbd className="rounded border border-[var(--border-subtle)] px-1 text-[10px] text-[var(--text-muted)]">
                Ctrl K
              </kbd>
            </span>
          )}
        </button>

        <NavLink
          to="/projects"
          onClick={() => setMobileSidebarOpen(false)}
          className={navLinkClass}
        >
          <FolderKanban className="h-4 w-4 shrink-0" />
          {!sidebarCollapsed && <span>Projects</span>}
        </NavLink>

        <NavLink
          to="/explore"
          onClick={() => setMobileSidebarOpen(false)}
          className={navLinkClass}
        >
          <Compass className="h-4 w-4 shrink-0" />
          {!sidebarCollapsed && <span>Explore</span>}
        </NavLink>

        <NavLink
          to="/plugins"
          onClick={() => setMobileSidebarOpen(false)}
          className={navLinkClass}
        >
          <Puzzle className="h-4 w-4 shrink-0" />
          {!sidebarCollapsed && <span>Plugins</span>}
        </NavLink>
      </div>

      {/* Conversation List Switcher */}
      {!sidebarCollapsed && (
        <>
          <div className="mx-2.5 mt-2 grid grid-cols-3 gap-1 rounded-lg bg-[var(--bg-primary)] p-1 text-[11px] font-medium">
            <button
              type="button"
              onClick={() => setSectionTab("recent")}
              className={cn(
                "rounded-md py-1 text-center cursor-pointer transition-colors",
                sectionTab === "recent"
                  ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] shadow-xs"
                  : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              )}
            >
              Recent
            </button>
            <button
              type="button"
              onClick={() => setSectionTab("starred")}
              className={cn(
                "rounded-md py-1 text-center cursor-pointer transition-colors",
                sectionTab === "starred"
                  ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] shadow-xs"
                  : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              )}
            >
              Starred
            </button>
            <button
              type="button"
              onClick={() => setSectionTab("archived")}
              className={cn(
                "rounded-md py-1 text-center cursor-pointer transition-colors",
                sectionTab === "archived"
                  ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] shadow-xs"
                  : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
              )}
            >
              Archived
            </button>
          </div>

          <div className="mt-2 flex-1 overflow-y-auto px-2.5 pb-3">
            {grouped.length === 0 ? (
              <p className="px-2 py-6 text-center text-xs text-[var(--text-muted)]">
                {sectionTab === "recent"
                  ? "No recent chats yet."
                  : sectionTab === "starred"
                    ? "No starred chats."
                    : "No archived chats."}
              </p>
            ) : (
              grouped.map((group) => (
                <div key={group.label} className="mb-3">
                  <div className="px-2 py-1 text-[11px] font-medium text-[var(--text-muted)]">
                    {group.label}
                  </div>
                  <div className="space-y-0.5">
                    {group.items.map((conv) => {
                      const active = location.pathname === `/chat/${conv.id}`;
                      return (
                        <div
                          key={conv.id}
                          className={cn(
                            "group relative flex items-center rounded-lg px-2 py-1.5 text-sm transition-colors",
                            active
                              ? "bg-[var(--bg-hover)] text-[var(--text-primary)] font-medium"
                              : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                          )}
                        >
                          {renamingId === conv.id ? (
                            <input
                              value={renameValue}
                              onChange={(e) => setRenameValue(e.target.value)}
                              onBlur={() => commitRename(conv.id)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") commitRename(conv.id);
                                if (e.key === "Escape") setRenamingId(null);
                              }}
                              autoFocus
                              className="w-full rounded border border-[var(--accent)] bg-[var(--bg-elevated)] px-1.5 py-0.5 text-xs text-[var(--text-primary)] focus:outline-none"
                            />
                          ) : (
                            <button
                              type="button"
                              onClick={() => {
                                setMobileSidebarOpen(false);
                                navigate(`/chat/${conv.id}`);
                              }}
                              className="flex-1 truncate text-left text-[13px] cursor-pointer"
                            >
                              {conv.is_starred && (
                                <Star className="mr-1.5 inline h-3 w-3 fill-current text-[var(--accent)]" />
                              )}
                              {conv.title}
                            </button>
                          )}

                          <button
                            type="button"
                            aria-label={`Actions for ${conv.title}`}
                            onClick={(e) => {
                              e.stopPropagation();
                              setMenuOpenId(menuOpenId === conv.id ? null : conv.id);
                            }}
                            className="ml-1 rounded p-1 text-[var(--text-muted)] opacity-0 group-hover:opacity-100 hover:bg-[var(--bg-primary)] hover:text-[var(--text-primary)] cursor-pointer"
                          >
                            <MoreHorizontal className="h-3.5 w-3.5" />
                          </button>

                          {menuOpenId === conv.id && (
                            <div
                              onMouseLeave={() => setMenuOpenId(null)}
                              className="absolute right-1 top-8 z-50 w-40 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-1 shadow-lg"
                            >
                              <button
                                type="button"
                                onClick={() => startRename(conv)}
                                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] cursor-pointer"
                              >
                                <Pencil className="h-3.5 w-3.5" />
                                Rename
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setMenuOpenId(null);
                                  updateConversation.mutate({
                                    id: conv.id,
                                    payload: { is_starred: !conv.is_starred },
                                  });
                                }}
                                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] cursor-pointer"
                              >
                                <Star className="h-3.5 w-3.5" />
                                {conv.is_starred ? "Unstar" : "Star"}
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setMenuOpenId(null);
                                  updateConversation.mutate({
                                    id: conv.id,
                                    payload: { is_archived: !conv.is_archived },
                                  });
                                }}
                                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] cursor-pointer"
                              >
                                {conv.is_archived ? (
                                  <>
                                    <ArchiveRestore className="h-3.5 w-3.5" />
                                    Restore
                                  </>
                                ) : (
                                  <>
                                    <Archive className="h-3.5 w-3.5" />
                                    Archive
                                  </>
                                )}
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setMenuOpenId(null);
                                  deleteConversation.mutate(conv.id);
                                  if (location.pathname === `/chat/${conv.id}`) navigate("/");
                                }}
                                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-[var(--danger)] hover:bg-[var(--bg-hover)] cursor-pointer"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                                Delete
                              </button>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))
            )}
          </div>
        </>
      )}

      {sidebarCollapsed && <div className="flex-1" />}

      {/* Bottom Profile & Settings */}
      <div className="border-t border-[var(--border-subtle)] p-2.5 space-y-1">
        <NavLink
          to="/settings"
          onClick={() => setMobileSidebarOpen(false)}
          className={navLinkClass}
        >
          <Settings className="h-4 w-4 shrink-0" />
          {!sidebarCollapsed && <span>Settings</span>}
        </NavLink>
        <button
          type="button"
          onClick={() => setAuthModalOpen(true)}
          className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-left text-xs text-[var(--text-muted)] hover:bg-[var(--bg-hover)] cursor-pointer"
        >
          <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[var(--bg-hover)] text-[var(--text-primary)]">
            <User className="h-3.5 w-3.5" />
          </div>
          {!sidebarCollapsed && (
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between">
                <span className="truncate font-medium text-[var(--text-primary)]">
                  {auth?.auth_provider !== "guest" && auth?.name ? auth.name : "Sign In / Account"}
                </span>
                {(!auth || auth.auth_provider === "guest") && (
                  <span className="text-[10px] font-semibold text-[var(--accent)]">Login</span>
                )}
              </div>
              <div className="truncate text-[11px]">
                {auth?.is_unlimited
                  ? "Owner · Unlimited"
                  : `${(auth?.credits_remaining_today ?? 5000).toLocaleString()} / ${(auth?.daily_credit_limit ?? 5000).toLocaleString()} cr`}
              </div>
            </div>
          )}
        </button>
      </div>
    </aside>
  );

  return (
    <>
      {/* Desktop persistent sidebar */}
      <div className="hidden h-full lg:block">{sidebarBody}</div>

      {/* Mobile trigger */}
      <button
        type="button"
        onClick={() => setMobileSidebarOpen(true)}
        aria-label="Open navigation menu"
        className="fixed left-3 top-2.5 z-30 inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-primary)] lg:hidden cursor-pointer"
      >
        <Menu className="h-4 w-4" />
      </button>

      {/* Mobile drawer */}
      {mobileSidebarOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/40"
            onClick={() => setMobileSidebarOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 h-full">{sidebarBody}</div>
        </div>
      )}
    </>
  );
}
