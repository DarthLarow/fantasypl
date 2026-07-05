"use client";

import { useEffect, useRef, useState } from "react";
import type { ChatResponse } from "@/lib/types";

interface ChatPanelProps {
  onSend: (message: string) => Promise<ChatResponse>;
}

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  actions?: ChatResponse;
}

function hasExecutedActions(response: ChatResponse): boolean {
  return (
    response.transfers.length > 0 ||
    response.rotations.length > 0 ||
    response.captain_player_id !== null ||
    response.formation !== null
  );
}

function ActionCard({ response }: { response: ChatResponse }) {
  const parts: string[] = [];
  if (response.transfers.length > 0) parts.push(`${response.transfers.length} transfer${response.transfers.length > 1 ? "s" : ""}`);
  if (response.rotations.length > 0) parts.push(`${response.rotations.length} rotation${response.rotations.length > 1 ? "s" : ""}`);
  if (response.captain_player_id) parts.push("captain");
  if (response.formation) parts.push("formation");

  return (
    <div className="flex flex-col gap-2 px-4 py-3 rounded-lg bg-surface border border-border-strong shadow-sm max-w-[85%]">
      <div className="flex items-center gap-2 font-mono text-2xs uppercase tracking-wider text-positive font-semibold">
        <span className="w-4 h-4 rounded-full bg-positive text-text-inverse inline-flex items-center justify-center text-[10px]">
          ✓
        </span>
        <span>{parts.join(" · ")}</span>
      </div>
      <div className="flex flex-col gap-2">
        {response.transfers.map((t, i) => (
          <div key={`out-${i}`} className="flex flex-col gap-2">
            <div className="grid grid-cols-[auto_1fr] gap-3 items-center px-3 py-2 rounded-md bg-surface-alt border border-border-muted text-xs">
              <span className="font-display font-bold text-2xs uppercase px-2 py-0.5 rounded-full bg-negative-tint text-negative">
                OUT
              </span>
              <span className="text-text-primary font-semibold">{t.player_out}</span>
            </div>
            <div className="grid grid-cols-[auto_1fr] gap-3 items-center px-3 py-2 rounded-md bg-surface-alt border border-border-muted text-xs">
              <span className="font-display font-bold text-2xs uppercase px-2 py-0.5 rounded-full bg-positive-tint text-positive">
                IN
              </span>
              <span className="text-text-primary font-semibold">{t.player_in}</span>
            </div>
          </div>
        ))}
        {response.rotations.map((r, i) => (
          <div key={`rot-${i}`} className="flex flex-col gap-2">
            <div className="grid grid-cols-[auto_1fr] gap-3 items-center px-3 py-2 rounded-md bg-surface-alt border border-border-muted text-xs">
              <span className="font-display font-bold text-2xs uppercase px-2 py-0.5 rounded-full bg-brand-tint text-brand">
                BENCH
              </span>
              <span className="text-text-primary font-semibold">{r.player_out}</span>
            </div>
            <div className="grid grid-cols-[auto_1fr] gap-3 items-center px-3 py-2 rounded-md bg-surface-alt border border-border-muted text-xs">
              <span className="font-display font-bold text-2xs uppercase px-2 py-0.5 rounded-full bg-brand-tint text-brand">
                START
              </span>
              <span className="text-text-primary font-semibold">{r.player_in}</span>
            </div>
          </div>
        ))}
        {response.captain_player_id && (
          <div className="grid grid-cols-[auto_1fr] gap-3 items-center px-3 py-2 rounded-md bg-surface-alt border border-border-muted text-xs">
            <span className="font-display font-bold text-2xs uppercase px-2 py-0.5 rounded-full bg-brand-tint text-brand">
              CPT
            </span>
            <span className="text-text-primary font-semibold">×2 points</span>
          </div>
        )}
        {response.formation && (
          <div className="grid grid-cols-[auto_1fr] gap-3 items-center px-3 py-2 rounded-md bg-surface-alt border border-border-muted text-xs">
            <span className="font-display font-bold text-2xs uppercase px-2 py-0.5 rounded-full bg-brand-tint text-brand">
              FORMATION
            </span>
            <span className="text-text-primary font-semibold">{response.formation}</span>
          </div>
        )}
      </div>
    </div>
  );
}

export function ChatPanel({ onSend }: ChatPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const historyEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    historyEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, loading]);

  useEffect(() => {
    // Auto-grow with content up to the max-height cap below (design/chat-panel.html's
    // composer never scrolls internally until it hits that cap) — reset to "auto"
    // first so shrinking (e.g. after send clears the input) is picked up too.
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [input]);

  const handleSend = async () => {
    const text = input.trim();
    if (!text || loading) return;
    setMessages((prev) => [...prev, { role: "user", content: text }]);
    setInput("");
    setLoading(true);
    try {
      const response = await onSend(text);
      setMessages((prev) => [...prev, { role: "assistant", content: response.message, actions: response }]);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Something went wrong reaching the assistant.";
      setMessages((prev) => [...prev, { role: "assistant", content: message }]);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <aside className="bg-surface rounded-xl border border-border shadow-md flex flex-col h-[720px]" aria-label="AI assistant">
      <header className="px-4 py-3 border-b border-border bg-surface-alt flex items-center gap-3">
        <div className="flex flex-col gap-0.5">
          <span className="font-display font-bold text-sm uppercase tracking-wide text-text-primary">AI Copilot</span>
          <span className="font-mono text-2xs uppercase tracking-wider text-text-muted">FantasyPL · v1</span>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto px-5 py-4 flex flex-col gap-4">
        {messages.length === 0 && (
          <p className="text-xs text-text-muted italic text-center py-8">
            Ask about transfers, captain picks, or squad shape.
          </p>
        )}
        {messages.map((msg, index) => {
          const hasErrors = msg.role === "assistant" && (msg.actions?.errors.length ?? 0) > 0;
          return (
            <div key={index} className={`flex flex-col gap-1 ${msg.role === "user" ? "items-end" : "items-start"}`}>
              <span
                className={`font-mono text-2xs uppercase tracking-wider ${
                  msg.role === "user" ? "text-accent-strong" : "text-brand-soft"
                }`}
              >
                {msg.role === "user" ? "You" : "FantasyPL"}
              </span>
              <p
                className={`text-sm leading-relaxed px-4 py-3 rounded-lg max-w-[85%] ${
                  msg.role === "user"
                    ? "bg-accent-tint text-text-primary"
                    : hasErrors
                    ? "bg-surface border border-caution-tint shadow-[inset_3px_0_0_var(--caution)] text-text-secondary"
                    : "bg-brand-tint text-text-secondary"
                }`}
              >
                {msg.content}
              </p>
              {hasErrors && (
                <span className="font-mono text-2xs uppercase tracking-wide text-caution flex items-center gap-2">
                  {msg.actions!.errors.join(" · ")}
                </span>
              )}
              {msg.actions && hasExecutedActions(msg.actions) && <ActionCard response={msg.actions} />}
            </div>
          );
        })}
        {loading && (
          <div className="flex flex-col gap-1 items-start">
            <span className="font-mono text-2xs uppercase tracking-wider text-brand-soft">FantasyPL · typing</span>
            <div className="px-4 py-3 rounded-lg bg-surface border border-border inline-flex items-center gap-1.5 w-fit">
              <span className="w-1.5 h-1.5 rounded-full bg-brand-soft animate-bounce" />
              <span className="w-1.5 h-1.5 rounded-full bg-brand-soft animate-bounce [animation-delay:150ms]" />
              <span className="w-1.5 h-1.5 rounded-full bg-brand-soft animate-bounce [animation-delay:300ms]" />
            </div>
          </div>
        )}
        <div ref={historyEndRef} />
      </div>

      <div className="border-t border-border p-3">
        <div className="flex items-end gap-2 bg-surface-alt border border-border-strong rounded-lg px-3 py-2 focus-within:border-accent">
          <textarea
            ref={textareaRef}
            rows={1}
            value={input}
            disabled={loading}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask FantasyPL — transfers, captain, squad shape…"
            className="flex-1 resize-none bg-transparent outline-none text-sm text-text-primary placeholder:text-text-muted disabled:cursor-not-allowed max-h-[120px] overflow-y-auto"
          />
          <button
            type="button"
            onClick={handleSend}
            disabled={loading || !input.trim()}
            aria-label="Send message"
            className="w-9 h-9 rounded-md bg-accent text-text-on-accent inline-flex items-center justify-center disabled:opacity-40 disabled:cursor-not-allowed flex-none"
          >
            →
          </button>
        </div>
      </div>
    </aside>
  );
}
