import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format, parseISO } from "date-fns";
import { api } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";
import { Link } from "@tanstack/react-router";

type NoteListItem = {
  id: string;
  title: string;
  source: string;
  createdAt: string;
};

export function NotesPage() {
  const { isAuthenticated } = useAuth();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("Weekly product sync");
  const [transcript, setTranscript] = useState(
    "We decided to delay the mobile launch by two weeks. Sarah owns the revised timeline. John will update stakeholders. Open question: do we keep the beta waitlist open?",
  );
  const [question, setQuestion] = useState(
    "What were the key decisions from product sync?",
  );
  const [answer, setAnswer] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedContent, setSelectedContent] = useState<string | null>(null);

  const notes = useQuery({
    queryKey: ["notes"],
    enabled: isAuthenticated,
    queryFn: () => api<{ notes: NoteListItem[] }>("/notes"),
  });

  const createNote = useMutation({
    mutationFn: () =>
      api("/notes", {
        body: { title, transcript },
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["notes"] });
    },
  });

  const ask = useMutation({
    mutationFn: () =>
      api<{ answer: string }>("/notes/ask", { body: { question } }),
    onSuccess: (data) => setAnswer(data.answer),
  });

  async function openNote(id: string) {
    const data = await api<{ note: { content: string } }>(`/notes/${id}`);
    setSelectedId(id);
    setSelectedContent(data.note.content);
  }

  if (!isAuthenticated) {
    return (
      <div className="space-y-4">
        <h1 className="font-[family-name:var(--font-display)] text-4xl">Notes</h1>
        <Link to="/login" className="text-[var(--color-accent)]">
          Sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="grid gap-10 lg:grid-cols-[1.1fr_0.9fr]">
      <section className="space-y-6">
        <div>
          <p className="text-sm font-medium uppercase tracking-[0.18em] text-[var(--color-accent)]">
            Meeting notes + RAG
          </p>
          <h1 className="font-[family-name:var(--font-display)] text-4xl">
            Capture, index, ask.
          </h1>
        </div>

        <div className="space-y-3 rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="w-full rounded-xl border border-[var(--color-line)] px-3 py-2 text-sm"
            placeholder="Note title"
          />
          <textarea
            value={transcript}
            onChange={(e) => setTranscript(e.target.value)}
            rows={7}
            className="w-full rounded-xl border border-[var(--color-line)] px-3 py-2 text-sm"
            placeholder="Paste transcript or rough notes"
          />
          <button
            type="button"
            disabled={createNote.isPending}
            onClick={() => createNote.mutate()}
            className="rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-sm font-medium text-white"
          >
            {createNote.isPending ? "Generating…" : "Generate & index notes"}
          </button>
        </div>

        <div className="space-y-3 rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-muted)]">
            Ask your notes
          </h2>
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            rows={3}
            className="w-full rounded-xl border border-[var(--color-line)] px-3 py-2 text-sm"
          />
          <button
            type="button"
            disabled={ask.isPending}
            onClick={() => ask.mutate()}
            className="rounded-full bg-[var(--color-ink)] px-5 py-2.5 text-sm font-medium text-white"
          >
            {ask.isPending ? "Searching…" : "Ask"}
          </button>
          {answer && (
            <pre className="whitespace-pre-wrap rounded-xl bg-[var(--color-accent-soft)] p-4 text-sm text-[var(--color-ink)]">
              {answer}
            </pre>
          )}
        </div>
      </section>

      <section className="space-y-4">
        <h2 className="font-[family-name:var(--font-display)] text-3xl">
          Library
        </h2>
        <ul className="divide-y divide-[var(--color-line)] overflow-hidden rounded-2xl border border-[var(--color-line)] bg-white/90">
          {(notes.data?.notes.length ?? 0) === 0 && (
            <li className="px-4 py-5 text-sm text-[var(--color-ink-muted)]">
              No notes yet.
            </li>
          )}
          {notes.data?.notes.map((n) => (
            <li key={n.id}>
              <button
                type="button"
                onClick={() => void openNote(n.id)}
                className={`w-full px-4 py-3 text-left text-sm ${
                  selectedId === n.id ? "bg-[var(--color-accent-soft)]" : ""
                }`}
              >
                <p className="font-medium">{n.title}</p>
                <p className="text-xs text-[var(--color-ink-muted)]">
                  {n.source} · {format(parseISO(n.createdAt), "MMM d, h:mm a")}
                </p>
              </button>
            </li>
          ))}
        </ul>
        {selectedContent && (
          <pre className="whitespace-pre-wrap rounded-2xl border border-[var(--color-line)] bg-white/90 p-4 text-sm leading-relaxed">
            {selectedContent}
          </pre>
        )}
      </section>
    </div>
  );
}
