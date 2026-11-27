import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { MessageSquare, Search, X } from "lucide-react";
import { apiClient } from "../../lib/api-client";
import { useAppStore } from "../../store/useAppStore";
import type { ConversationSearchHit } from "../../types/api";

export function SearchDialog() {
  const { searchOpen, setSearchOpen } = useAppStore();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<ConversationSearchHit[]>([]);
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    if (!searchOpen) return;
    const trimmed = query.trim();
    if (!trimmed) {
      setResults([]);
      return;
    }
    const timer = setTimeout(async () => {
      setLoading(true);
      try {
        const hits = await apiClient.searchConversations(trimmed);
        setResults(hits);
      } finally {
        setLoading(false);
      }
    }, 200);
    return () => clearTimeout(timer);
  }, [query, searchOpen]);

  if (!searchOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/45 p-4 pt-20">
      <div
        role="dialog"
        aria-label="Search conversations"
        className="w-full max-w-lg overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] shadow-xl"
      >
        <div className="flex items-center gap-2 border-b border-[var(--border-subtle)] px-4 py-3">
          <Search className="h-4 w-4 text-[var(--text-muted)]" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search conversation titles and messages..."
            autoFocus
            className="flex-1 bg-transparent text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
          />
          <button
            type="button"
            onClick={() => setSearchOpen(false)}
            aria-label="Close search"
            className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--bg-hover)] cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-80 overflow-y-auto p-2">
          {loading && (
            <p className="py-6 text-center text-xs text-[var(--text-muted)]">Searching...</p>
          )}
          {!loading && query.trim() && results.length === 0 && (
            <p className="py-6 text-center text-xs text-[var(--text-muted)]">
              No matching conversations found.
            </p>
          )}
          {!query.trim() && (
            <p className="py-6 text-center text-xs text-[var(--text-muted)]">
              Type keywords to search across all saved conversations.
            </p>
          )}
          {results.map((hit) => (
            <button
              key={hit.conversation.id}
              type="button"
              onClick={() => {
                setSearchOpen(false);
                navigate(`/chat/${hit.conversation.id}`);
              }}
              className="flex w-full items-start gap-3 rounded-xl px-3 py-2.5 text-left hover:bg-[var(--bg-hover)] cursor-pointer"
            >
              <MessageSquare className="mt-0.5 h-4 w-4 shrink-0 text-[var(--text-muted)]" />
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-medium text-[var(--text-primary)]">
                  {hit.conversation.title}
                </div>
                {hit.matched_snippet && (
                  <p className="mt-0.5 line-clamp-2 text-xs text-[var(--text-secondary)]">
                    {hit.matched_snippet}
                  </p>
                )}
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
