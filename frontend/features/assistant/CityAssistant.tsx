"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useAssistantChatMutation, useAssistantStatus } from "@/hooks/useApiQueries";
import { useSelectedArea } from "@/hooks/useSelectedArea";
import {
  ASSISTANT_COPY,
  ASSISTANT_ESTIMATE_NOTE,
  assistantStarterQuestions,
  cityLabel,
  isArabicText,
} from "@/lib/presentation/labels";
import type { AssistantChatMessage } from "@/types";

/** Keep the request inside the backend's per-message limit. */
const MAX_QUESTION_CHARS = 600;
/** Only the most recent turns are sent, matching the backend's window. */
const HISTORY_LIMIT = 10;

function looksLikeEstimate(text: string): boolean {
  return /estimat|تقدير/i.test(text);
}

/**
 * Floating "Ask about your city" chat.
 *
 * Hidden unless the backend reports the assistant as enabled, so the rest of the
 * site behaves exactly as before when it is switched off.
 */
export function CityAssistant() {
  const { data: status } = useAssistantStatus();
  const { validation } = useSelectedArea();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [messages, setMessages] = useState<AssistantChatMessage[]>([]);
  const [failedQuestion, setFailedQuestion] = useState<string | null>(null);
  const mutation = useAssistantChatMutation();
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const area = validation.status === "valid" ? validation.area : null;
  const enabled = status?.enabled === true && area !== null;
  const cityName = area ? cityLabel(area) : "";
  const starters = area ? assistantStarterQuestions(cityName) : [];

  useEffect(() => {
    if (!open) return;
    inputRef.current?.focus();
  }, [open]);

  useEffect(() => {
    const node = scrollRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [messages, mutation.isPending, open]);

  const ask = useCallback(
    async (question: string, options?: { appendUser?: boolean }) => {
      const text = question.trim();
      if (!text || !area) return;
      const appendUser = options?.appendUser ?? true;
      const userTurn: AssistantChatMessage = { role: "user", content: text };
      const history: AssistantChatMessage[] = appendUser
        ? [...messages, userTurn].slice(-HISTORY_LIMIT)
        : messages.slice(-HISTORY_LIMIT);
      if (appendUser) setMessages(history);
      setFailedQuestion(null);
      setDraft("");
      try {
        const result = await mutation.mutateAsync({ areaId: area.area_id, messages: history });
        setMessages((previous) => [...previous, { role: "assistant", content: result.answer }]);
      } catch {
        setFailedQuestion(text);
      }
    },
    [area, messages, mutation]
  );

  if (!enabled) return null;

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void ask(draft);
  };

  const lastAnswer = [...messages].reverse().find((message) => message.role === "assistant");

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-controls="city-assistant-panel"
        className="fixed bottom-4 end-4 z-40 rounded-full bg-teal-700 px-4 py-3 text-sm font-medium text-white shadow-lg transition hover:bg-teal-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2"
      >
        {open ? ASSISTANT_COPY.close : ASSISTANT_COPY.button}
      </button>

      {open ? (
        <section
          id="city-assistant-panel"
          role="dialog"
          aria-label={ASSISTANT_COPY.title}
          className="fixed bottom-20 end-2 z-40 flex max-h-[70vh] w-[calc(100vw-1rem)] max-w-md flex-col overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-2xl sm:end-4"
        >
          <header className="border-b border-stone-200 px-4 py-3">
            <h2 className="text-sm font-semibold text-stone-900">{ASSISTANT_COPY.title}</h2>
            <p className="mt-0.5 text-xs text-stone-500">
              {cityName ? `${ASSISTANT_COPY.subtitle} · ${cityName}` : ASSISTANT_COPY.subtitle}
            </p>
          </header>

          <div ref={scrollRef} className="flex-1 space-y-3 overflow-y-auto px-4 py-3" aria-live="polite">
            {messages.length === 0 ? (
              <div className="space-y-3">
                <p className="text-sm text-stone-600">{ASSISTANT_COPY.intro}</p>
                <p className="text-xs font-medium uppercase tracking-wide text-stone-500">
                  {ASSISTANT_COPY.startersLabel}
                </p>
                <div className="flex flex-wrap gap-2">
                  {starters.map((question) => (
                    <button
                      key={question}
                      type="button"
                      onClick={() => void ask(question)}
                      className="rounded-full border border-stone-300 bg-stone-50 px-3 py-1.5 text-start text-xs text-stone-700 transition hover:border-teal-600 hover:text-teal-800"
                    >
                      {question}
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            {messages.map((message, index) => {
              const isVisitor = message.role === "user";
              const dir = isArabicText(message.content) ? "rtl" : "ltr";
              return (
                <div
                  key={`${message.role}-${index}`}
                  className={isVisitor ? "flex justify-end" : "flex justify-start"}
                >
                  <p
                    dir={dir}
                    className={[
                      "max-w-[85%] whitespace-pre-line rounded-2xl px-3 py-2 text-sm",
                      isVisitor
                        ? "bg-teal-700 text-white"
                        : "bg-stone-100 text-stone-800",
                    ].join(" ")}
                  >
                    {message.content}
                  </p>
                </div>
              );
            })}

            {mutation.isPending ? (
              <p className="text-xs text-stone-500">{ASSISTANT_COPY.thinking}</p>
            ) : null}

            {failedQuestion ? (
              <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2" role="alert">
                <p className="text-xs text-rose-800">{ASSISTANT_COPY.error}</p>
                <button
                  type="button"
                  onClick={() => void ask(failedQuestion, { appendUser: false })}
                  className="mt-1 text-xs font-medium text-rose-900 underline"
                >
                  {ASSISTANT_COPY.tryAgain}
                </button>
              </div>
            ) : null}

            {lastAnswer && looksLikeEstimate(lastAnswer.content) ? (
              <p className="text-xs text-stone-500">{ASSISTANT_ESTIMATE_NOTE}</p>
            ) : null}
          </div>

          <form onSubmit={onSubmit} className="border-t border-stone-200 px-3 py-2">
            <div className="flex items-center gap-2">
              <input
                ref={inputRef}
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                maxLength={MAX_QUESTION_CHARS}
                placeholder={ASSISTANT_COPY.placeholder}
                aria-label={ASSISTANT_COPY.placeholder}
                className="min-w-0 flex-1 rounded-full border border-stone-300 px-3 py-2 text-sm text-stone-900 placeholder:text-stone-400 focus:border-teal-600 focus:outline-none"
              />
              <button
                type="submit"
                disabled={mutation.isPending || draft.trim().length === 0}
                className="rounded-full bg-teal-700 px-3 py-2 text-sm font-medium text-white transition disabled:opacity-50"
              >
                {ASSISTANT_COPY.send}
              </button>
            </div>
            <p className="mt-2 text-[11px] leading-snug text-stone-500">{ASSISTANT_COPY.note}</p>
          </form>
        </section>
      ) : null}
    </>
  );
}
