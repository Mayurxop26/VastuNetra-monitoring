import { formatDateTime } from "../utils/format";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { notificationsApi } from "../api";

export const POLL_MS = 60000;

const KIND_ICONS = { upload_to_review: "📷", suspicious_image: "⚠️", stage_delayed: "⏰", photo_rejected: "✖" };

/** In-app notifications: unread count checked every minute, list on click. */
export default function NotificationBell({ big = false }) {
  const [count, setCount] = useState(0);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState(null);
  const navigate = useNavigate();
  const box = useRef(null);

  const refresh = useCallback(() => {
    notificationsApi.unreadCount().then(setCount).catch(() => {});
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, POLL_MS);
    return () => clearInterval(t);
  }, [refresh]);

  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => box.current && !box.current.contains(e.target) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const toggle = async () => {
    const next = !open;
    setOpen(next);
    if (next) {
      const data = await notificationsApi.list({ per_page: 15 }).catch(() => null);
      setItems(data?.items || []);
      if (data) setCount(data.unread_count);
    }
  };

  const openItem = async (n) => {
    if (!n.read) {
      await notificationsApi.read(n.id).catch(() => {});
      setCount((c) => Math.max(0, c - 1));
    }
    setOpen(false);
    if (n.link) navigate(n.link);
  };

  const readAll = async () => {
    await notificationsApi.readAll().catch(() => {});
    setCount(0);
    setItems((list) => list?.map((n) => ({ ...n, read: true })));
  };

  return (
    <div className="bell" ref={box}>
      <button className={big ? "btn btn-big btn-light bell-button" : "btn btn-light btn-sm bell-button"}
              onClick={toggle} aria-expanded={open}
              aria-label={count ? `Notifications, ${count} unread` : "Notifications"}>
        🔔{count > 0 && <span className="bell-count">{count > 99 ? "99+" : count}</span>}
      </button>
      {open && (
        <div className="bell-panel" role="dialog" aria-label="Notifications">
          <div className="bell-head">
            <strong>Notifications</strong>
            {count > 0 && <button className="btn btn-light btn-sm" onClick={readAll}>Mark all read</button>}
          </div>
          {items === null && <p className="muted small">Loading…</p>}
          {items?.length === 0 && <p className="muted small">No notifications yet.</p>}
          <ul>
            {items?.map((n) => (
              <li key={n.id}>
                <button className={n.read ? "bell-item" : "bell-item unread"} onClick={() => openItem(n)}>
                  <span aria-hidden="true">{KIND_ICONS[n.kind]}</span>
                  <span>
                    <span className="bell-title">{n.title}</span>
                    <span className="small muted bell-body">{n.body}</span>
                    <span className="small muted">{formatDateTime(n.created_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
