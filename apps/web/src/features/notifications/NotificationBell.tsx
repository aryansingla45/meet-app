import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format, parseISO } from "date-fns";
import { api } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";

type Notification = {
  id: string;
  type: string;
  title: string;
  body: string | null;
  readAt: string | null;
  createdAt: string;
};

export function NotificationBell() {
  const { isAuthenticated } = useAuth();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["notifications"],
    enabled: isAuthenticated,
    queryFn: () =>
      api<{ notifications: Notification[] }>("/notifications?unread=false"),
    refetchInterval: 60_000,
  });

  useEffect(() => {
    if (!isAuthenticated) return;

    const es = new EventSource("/api/v1/notifications/stream", {
      withCredentials: true,
    });

    es.addEventListener("notification", (event) => {
      const data = JSON.parse((event as MessageEvent).data) as Notification;
      setToast(data.title);
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
      setTimeout(() => setToast(null), 4000);
    });

    es.onerror = () => {
      // browser will retry; avoid noisy logs
    };

    return () => es.close();
  }, [isAuthenticated, queryClient]);

  const markRead = useMutation({
    mutationFn: (id: string) =>
      api(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const markAll = useMutation({
    mutationFn: () => api("/notifications/read-all", { method: "POST" }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  if (!isAuthenticated) return null;

  const unread =
    list.data?.notifications.filter((n) => !n.readAt).length ?? 0;

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="relative rounded-full border border-[var(--color-line)] px-3 py-1 text-xs"
        aria-label="Notifications"
      >
        Alerts
        {unread > 0 && (
          <span className="ml-1 inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-[var(--color-accent)] px-1 text-[10px] text-white">
            {unread}
          </span>
        )}
      </button>

      {toast && (
        <div className="absolute right-0 top-10 z-50 w-64 rounded-xl border border-[var(--color-line)] bg-white p-3 text-xs shadow-lg">
          {toast}
        </div>
      )}

      {open && (
        <div className="absolute right-0 top-10 z-40 w-80 rounded-2xl border border-[var(--color-line)] bg-white shadow-xl">
          <div className="flex items-center justify-between border-b border-[var(--color-line)] px-3 py-2">
            <span className="text-xs font-semibold uppercase tracking-wide text-[var(--color-ink-muted)]">
              Notifications
            </span>
            <button
              type="button"
              className="text-xs text-[var(--color-accent)]"
              onClick={() => markAll.mutate()}
            >
              Mark all read
            </button>
          </div>
          <ul className="max-h-80 overflow-auto">
            {(list.data?.notifications.length ?? 0) === 0 && (
              <li className="px-3 py-4 text-xs text-[var(--color-ink-muted)]">
                No alerts yet
              </li>
            )}
            {list.data?.notifications.map((n) => (
              <li
                key={n.id}
                className={`border-b border-[var(--color-line)]/50 px-3 py-3 text-xs ${
                  n.readAt ? "opacity-60" : ""
                }`}
              >
                <button
                  type="button"
                  className="w-full text-left"
                  onClick={() => {
                    if (!n.readAt) markRead.mutate(n.id);
                  }}
                >
                  <p className="font-medium">{n.title}</p>
                  {n.body && (
                    <p className="mt-0.5 text-[var(--color-ink-muted)]">
                      {n.body}
                    </p>
                  )}
                  <p className="mt-1 text-[10px] text-[var(--color-ink-muted)]">
                    {format(parseISO(n.createdAt), "MMM d, h:mm a")}
                  </p>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
