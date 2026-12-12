import { useEffect, useState, type FormEvent } from "react";
import { ApiError, errorMessage, request, type Report } from "./api";
import { ReportPhoto } from "./report-photo";

type WorkItem = Report & { assigned_staff_id: string | null };
type StaffOption = { id: string; full_name: string };
type Update = { id: string; new_status: string; note: string; created_at: string };
const limit = 20;

export function History({ id, token }: { id: string; token: string }) {
  const [updates, setUpdates] = useState<Update[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    request<Update[]>(`/complaints/${id}/history`, { token, signal: controller.signal })
      .then(setUpdates)
      .catch((failure) => { if (!controller.signal.aborted) setError(errorMessage(failure)); });
    return () => controller.abort();
  }, [id, token]);
  if (error) return <p role="alert" className="error">{error}</p>;
  if (!updates) return <p role="status">Loading status history…</p>;
  return (
    <ol className="history">
      <li>Submitted</li>
      {updates.map((update) => (
        <li key={update.id}>
          <span className="status" data-status={update.new_status}>{update.new_status.replaceAll("_", " ")}</span>
          {" "}{update.note}
          <small>{new Date(update.created_at).toLocaleString()}</small>
        </li>
      ))}
    </ol>
  );
}

export function Workspace({
  role, token, expire,
}: { role: string; token: string; expire: () => void }) {
  const admin = role === "admin";
  const path = admin ? "/admin/complaints" : "/staff/tasks";
  const [items, setItems] = useState<WorkItem[]>();
  const [staff, setStaff] = useState<StaffOption[]>([]);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [actionError, setActionError] = useState("");
  const [reload, setReload] = useState(0);
  const [openId, setOpenId] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      request<WorkItem[]>(`${path}?limit=${limit}&offset=${offset}`, { token, signal: controller.signal }),
      admin ? request<StaffOption[]>("/admin/staff", { token, signal: controller.signal }) : [],
    ]).then(([reports, options]) => {
      if (controller.signal.aborted) return;
      setItems(reports);
      setStaff(options);
    }).catch((failure) => {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) expire();
      else setError(errorMessage(failure));
    });
    return () => controller.abort();
  }, [admin, expire, offset, path, reload, token]);

  async function update(event: FormEvent<HTMLFormElement>, item: WorkItem) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(item.id);
    setActionError("");
    try {
      const updated = await request<WorkItem>(`${path}/${item.id}/${admin ? "assign" : "status"}`, {
        token, method: "PATCH",
        body: admin ? { staff_id: data.get("staff") } : {
          status: item.status === "assigned" ? "in_progress" : "resolved", note: data.get("note"),
        },
      });
      setItems((current) => current?.map((report) => report.id === updated.id ? updated : report));
      if (!admin) form.reset();
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) expire();
      else setActionError(errorMessage(failure));
    } finally {
      setBusy("");
    }
  }

  function changePage(next: number) {
    setItems(undefined);
    setError("");
    setActionError("");
    setOffset(next);
  }

  return (
    <section className="panel">
      <h2>{admin ? "All reports" : "Assigned tasks"}</h2>
      {error ? (
        <><p role="alert" className="error">{error}</p><button className="secondary" onClick={() => {
          setError("");
          setReload((value) => value + 1);
        }}>Try again</button></>
      ) : !items ? <p role="status">Loading reports…</p> : (
        <>
          {items.length === 0 && <p>{offset ? "No more reports." : admin ? "No reports have been submitted." : "No tasks are assigned to you."}</p>}
          {admin && staff.length === 0 && <p>Create a staff account to assign reports.</p>}
          <ul className="reports">
            {items.map((item) => (
              <li key={item.id}>
                <details name="work-report" onToggle={(event) => {
                  if (event.currentTarget.open) setOpenId(item.id);
                  else setOpenId((id) => id === item.id ? "" : id);
                }}>
                  <summary><span>{item.title}</span><span className="status" data-status={item.status}>{item.status.replaceAll("_", " ")}</span></summary>
                  <p className="report-description">{item.description}</p>
                  <p className="report-meta">{item.category} · {item.latitude}, {item.longitude}</p>
                  {openId === item.id && item.has_photo && <ReportPhoto id={item.id} token={token} />}
                  {admin && item.assigned_staff_id && (
                    <p>Assigned to {staff.find((option) => option.id === item.assigned_staff_id)?.full_name ?? "staff"}</p>
                  )}
                  {admin && staff.length > 0 && ["submitted", "assigned"].includes(item.status) && (
                    <form className="work-form" onSubmit={(event) => update(event, item)}>
                      <label>Staff member
                        <select name="staff" required defaultValue={item.assigned_staff_id ?? ""}>
                          <option value="" disabled>Choose a staff member</option>
                          {staff.map((option) => <option key={option.id} value={option.id}>{option.full_name}</option>)}
                        </select>
                      </label>
                      <button className="primary" disabled={Boolean(busy)}>{item.assigned_staff_id ? "Update assignment" : "Assign report"}</button>
                    </form>
                  )}
                  {!admin && ["assigned", "in_progress"].includes(item.status) && (
                    <form className="work-form" onSubmit={(event) => update(event, item)}>
                      <label>Public progress note<textarea name="note" rows={3} required maxLength={1000} /></label>
                      <button className="primary" disabled={Boolean(busy)}>{item.status === "assigned" ? "Start work" : "Resolve report"}</button>
                    </form>
                  )}
                </details>
              </li>
            ))}
          </ul>
          {actionError && <p role="alert" className="error">{actionError}</p>}
          {(offset > 0 || items.length === limit) && (
            <div className="pagination">
              <button className="secondary" disabled={offset === 0 || Boolean(busy)} onClick={() => changePage(offset - limit)}>Previous</button>
              <button className="secondary" disabled={items.length < limit || Boolean(busy)} onClick={() => changePage(offset + limit)}>Next</button>
            </div>
          )}
        </>
      )}
    </section>
  );
}
