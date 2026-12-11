import { useCallback, useEffect, useState } from "react";
import { Bot, Plus, Send, Sparkles, ThumbsDown, ThumbsUp, Trash2 } from "lucide-react";

import { StatusBadge } from "../../components/StatusBadge";
import {
  deleteConversation,
  getConversationDetail,
  listConversations,
  streamChatQuery,
  submitMessageFeedback,
} from "../../services/apiClient";

const STARTER_PROMPTS = [
  "Summarize the main policies in our uploaded documents.",
  "What key deadlines, numbers, or SLA targets are documented?",
  "List any security or compliance requirements mentioned.",
];

export function ChatPage({ token, workspaceId, llmProvider }) {
  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [prompt, setPrompt] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [feedbackNotice, setFeedbackNotice] = useState("");

  const refreshConversations = useCallback(async () => {
    try {
      const list = await listConversations({ token, workspaceId });
      setConversations(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversations.");
    }
  }, [token, workspaceId]);

  useEffect(() => {
    refreshConversations();
  }, [refreshConversations]);

  async function selectConversation(convId) {
    setActiveId(convId);
    setError("");
    try {
      const detail = await getConversationDetail({ token, workspaceId, conversationId: convId });
      setMessages(detail.messages || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversation.");
    }
  }

  async function submitPrompt(textToSend) {
    const cleanPrompt = textToSend.trim();
    if (!cleanPrompt || sending) return;
    setSending(true);
    setError("");
    setFeedbackNotice("");
    setPrompt("");

    const tempUserId = `tmp-u-${Date.now()}`;
    const tempBotId = `tmp-a-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: tempUserId, role: "user", content: cleanPrompt },
      {
        id: tempBotId,
        role: "assistant",
        content: "",
        citations: [],
        insufficient_evidence: false,
        streaming: true,
      },
    ]);

    let resolvedConvId = activeId;
    try {
      await streamChatQuery({
        token,
        workspaceId,
        query: cleanPrompt,
        conversationId: activeId,
        onToken: (delta) => {
          setMessages((prev) =>
            prev.map((m) => (m.id === tempBotId ? { ...m, content: m.content + delta } : m))
          );
        },
        onCitations: (citations) => {
          setMessages((prev) =>
            prev.map((m) => (m.id === tempBotId ? { ...m, citations } : m))
          );
        },
        onDone: (doneEvt) => {
          resolvedConvId = doneEvt.conversation_id;
        },
      });
      if (resolvedConvId) {
        await selectConversation(resolvedConvId);
      }
      await refreshConversations();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== tempBotId || m.content));
      setError(err instanceof Error ? err.message : "Failed to send message.");
    } finally {
      setSending(false);
    }
  }

  async function handleSend(e) {
    e.preventDefault();
    await submitPrompt(prompt);
  }

  async function handleDelete(convId) {
    await deleteConversation({ token, workspaceId, conversationId: convId });
    if (activeId === convId) {
      setActiveId(null);
      setMessages([]);
    }
    await refreshConversations();
  }

  async function handleFeedback(messageId, rating) {
    await submitMessageFeedback({ token, workspaceId, messageId, rating });
    setFeedbackNotice(`Feedback recorded (${rating}).`);
  }

  return (
    <div className="grid gap-4 lg:grid-cols-12">
      <aside className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs lg:col-span-4">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
            Conversations
          </h2>
          <button
            type="button"
            onClick={() => {
              setActiveId(null);
              setMessages([]);
            }}
            className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-slate-800"
          >
            <Plus className="h-3.5 w-3.5" />
            New Chat
          </button>
        </div>

        <div className="mt-3 space-y-1.5">
          {conversations.length === 0 ? (
            <p className="text-xs text-slate-500">No conversations in this workspace yet.</p>
          ) : (
            conversations.map((c) => (
              <div
                key={c.id}
                className={`flex items-center justify-between rounded-lg px-2.5 py-2 text-xs ${
                  activeId === c.id ? "bg-emerald-50 text-emerald-900" : "hover:bg-slate-50"
                }`}
              >
                <button
                  type="button"
                  onClick={() => selectConversation(c.id)}
                  className="min-w-0 flex-1 truncate text-left font-medium"
                >
                  {c.title}
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(c.id)}
                  className="ml-2 text-slate-400 hover:text-rose-600"
                  aria-label={`Delete ${c.title}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </aside>

      <section className="flex min-h-[540px] flex-col rounded-xl border border-slate-200 bg-white p-4 shadow-xs lg:col-span-8">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
          <span className="text-xs font-semibold text-slate-800">
            AI Knowledge Chatbot (SSE Streaming + Citations)
          </span>
          <StatusBadge tone="neutral">
            LangChain LCEL • {llmProvider || "auto"}
          </StatusBadge>
        </div>
        {error && (
          <div className="mb-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {error}
          </div>
        )}
        {feedbackNotice && (
          <div className="mb-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-700">
            {feedbackNotice}
          </div>
        )}

        <div className="flex-1 space-y-3 overflow-y-auto pr-1">
          {messages.length === 0 ? (
            <div className="py-10 text-center">
              <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
                <Bot className="h-5 w-5" />
              </div>
              <h3 className="mt-3 text-sm font-semibold text-slate-900">
                OpsPilot Grounded AI Chatbot
              </h3>
              <p className="mt-1 text-xs text-slate-500">
                Powered by LangChain + LangGraph + pgvector. Ask anything about your uploaded files.
              </p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {STARTER_PROMPTS.map((sp) => (
                  <button
                    key={sp}
                    type="button"
                    onClick={() => submitPrompt(sp)}
                    className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-700 hover:border-emerald-300 hover:bg-emerald-50"
                  >
                    <Sparkles className="h-3 w-3 text-emerald-600" />
                    {sp}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={`rounded-xl p-3.5 text-sm ${
                  m.role === "user"
                    ? "ml-auto max-w-[85%] bg-slate-900 text-white"
                    : "mr-auto max-w-[92%] border border-slate-200 bg-slate-50 text-slate-800"
                }`}
              >
                <div className="whitespace-pre-wrap">
                  {m.content || (m.streaming ? "Thinking..." : "")}
                </div>
                {m.role === "assistant" && !m.streaming && (
                  <div className="mt-2.5 space-y-2 border-t border-slate-200 pt-2 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <StatusBadge tone={m.insufficient_evidence ? "warning" : "healthy"}>
                          {m.insufficient_evidence ? "Refused" : "Cited"}
                        </StatusBadge>
                        {m.model_name && <StatusBadge tone="neutral">{m.model_name}</StatusBadge>}
                        {m.citations?.map((cit) => (
                          <span
                            key={cit.chunk_id}
                            className="rounded bg-white px-2 py-0.5 text-[11px] font-medium text-emerald-700 ring-1 ring-emerald-200"
                          >
                            [C{cit.citation_index}] {cit.filename} p.{cit.page_number}
                          </span>
                        ))}
                      </div>
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleFeedback(m.id, "helpful")}
                          className="rounded p-1 text-slate-500 hover:bg-white hover:text-emerald-700"
                          aria-label="Helpful"
                        >
                          <ThumbsUp className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleFeedback(m.id, "incorrect")}
                          className="rounded p-1 text-slate-500 hover:bg-white hover:text-rose-700"
                          aria-label="Incorrect"
                        >
                          <ThumbsDown className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            ))
          )}
        </div>

        <form onSubmit={handleSend} className="mt-4 flex gap-2 border-t border-slate-100 pt-3">
          <input
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Ask a question grounded in your workspace documents..."
            className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={sending}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-60"
          >
            <Send className="h-3.5 w-3.5" />
            {sending ? "Streaming..." : "Send"}
          </button>
        </form>
      </section>
    </div>
  );
}
