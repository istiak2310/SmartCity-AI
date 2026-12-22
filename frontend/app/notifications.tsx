"use client";

import { useEffect, useState } from "react";
import { ApiError, errorMessage, request } from "./api";

type NotificationItem = {
  id: string;
  complaint_id: string;
  message: string;
  created_at: string;
  read_at: string | null;
};
type NotificationPage = { items: NotificationItem[]; unread_count: number };
const pageSize = 20;

export function useNotificationInbox(token: string, visible: boolean, expire: () => void) {
  const [data, setData] = useState<NotificationPage>();
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    setData(undefined);
    setOffset(0);
    setError("");
    setUnread(0);
  }, [token]);

  useEffect(() => {
    setData(undefined);
    setError("");
  }, [visible]);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    let pending = false;
    async function refresh() {
      if (pending || controller.signal.aborted) return;
      pending = true;
      try {
        const page = await request<NotificationPage>(
          `/notifications?limit=${visible ? pageSize : 1}&offset=${visible ? offset : 0}`,
          { token, signal: controller.signal },
        );
        if (!controller.signal.aborted) {
          if (visible) setData(page);
          setUnread(page.unread_count);
          setError("");
        }
      } catch (failure) {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) expire();
        else if (visible) setError(errorMessage(failure));
      } finally {
        pending = false;
      }
    }
    void refresh();
    const interval = window.setInterval(refresh, 15_000);
    return () => {
      controller.abort();
      window.clearInterval(interval);
    };
  }, [token, visible, offset, revision, expire]);

  useEffect(() => {
    if (!token) return;
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = process.env.NEXT_PUBLIC_SMARTCITY_WS_URL ?? `${protocol}//${window.location.host}/api/v1/notifications/live`;
    const socket = new WebSocket(url);
    socket.addEventListener("open", () => socket.send(token));
    socket.addEventListener("message", () => setRevision((value) => value + 1));
    // Polling continues when a deployment cannot proxy WebSocket connections.
    socket.addEventListener("error", () => socket.close());
    return () => socket.close();
  }, [token]);

  async function markRead(id?: string) {
    setBusy(true);
    try {
      await request(id ? `/notifications/${id}/read` : "/notifications/read-all", { token, method: "PATCH" });
      setRevision((current) => current + 1);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) expire();
      else setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return {
    data, error, busy, offset, markRead,
    unread,
    changePage(next: number) {
      setData(undefined);
      setOffset(next);
    },
    reload() { setRevision((current) => current + 1); },
  };
}

export function NotificationInbox({ inbox }: { inbox: ReturnType<typeof useNotificationInbox> }) {
  const { data, error, busy, offset } = inbox;
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>Inbox</h2>
        <button className="secondary" disabled={busy || !data?.unread_count}
          onClick={() => inbox.markRead()}>Mark all read</button>
      </div>
      {error && <p role="alert" className="error">{error} <button className="inline-link" onClick={inbox.reload}>Retry</button></p>}
      {!data ? !error && <p role="status">Loading notifications…</p> : <>
        {data.items.length === 0 && <p className="empty-reports">No notifications on this page.</p>}
        <ul className="notification-list">
          {data.items.map((item) => (
            <li key={item.id} className={item.read_at ? "" : "unread"}>
              <div>
                <strong>{item.message}</strong>
                <p className="report-meta">{new Date(item.created_at).toLocaleString()}</p>
              </div>
              {!item.read_at && <button className="secondary" disabled={busy} onClick={() => inbox.markRead(item.id)}>
                Mark read
              </button>}
            </li>
          ))}
        </ul>
        {(offset > 0 || data.items.length === pageSize) && <div className="pagination">
          <button className="secondary" disabled={offset === 0 || busy} onClick={() => inbox.changePage(offset - pageSize)}>Previous</button>
          <button className="secondary" disabled={data.items.length < pageSize || busy} onClick={() => inbox.changePage(offset + pageSize)}>Next</button>
        </div>}
      </>}
    </section>
  );
}
