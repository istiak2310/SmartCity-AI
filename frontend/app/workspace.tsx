import { useEffect, useState, type FormEvent } from "react";
import { ApiError, errorMessage, request, type Report } from "./api";
import { ReportPhoto } from "./report-photo";
import { DepartmentManagement, DepartmentOptions, type Department, type StaffOption } from "./departments";

type WorkItem = Report & {
  assigned_staff_id: string | null;
  department_id: string | null;
  resolution_due_at: string | null;
};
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
  const [departments, setDepartments] = useState<Department[]>([]);
  const [routing, setRouting] = useState<Record<string, string>>({});
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [actionError, setActionError] = useState("");
  const [reload, setReload] = useState(0);
  const [openId, setOpenId] = useState("");
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const interval = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(interval);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      request<WorkItem[]>(`${path}?limit=${limit}&offset=${offset}${overdueOnly ? "&overdue=true" : ""}`, {
        token, signal: controller.signal,
      }),
      admin ? request<StaffOption[]>("/admin/staff", { token, signal: controller.signal }) : [],
      admin ? request<Department[]>("/admin/departments", { token, signal: controller.signal }) : [],
    ]).then(([reports, options, departmentList]) => {
      if (controller.signal.aborted) return;
      setItems(reports);
      setStaff(options);
      setDepartments(departmentList);
    }).catch((failure) => {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) expire();
      else setError(errorMessage(failure));
    });
    return () => controller.abort();
  }, [admin, expire, offset, overdueOnly, path, reload, token]);

  async function update(event: FormEvent<HTMLFormElement>, item: WorkItem) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(item.id);
    setActionError("");
    try {
      let endpoint = admin ? "assign" : "status";
      let body: object = admin
        ? { staff_id: data.get("staff"), department_id: data.get("department") || null }
        : {
          status: item.status === "assigned" ? "in_progress" : "resolved", note: data.get("note"),
        };
      const photo = data.get("photo");
      if (!admin && item.status === "in_progress" && photo instanceof File && photo.name) {
        if (photo.size > 5 * 1024 * 1024) {
          setActionError("Photo must be 5 MB or smaller.");
          return;
        }
        endpoint = "resolve-with-photo";
        body = data;
      }
      const updated = await request<WorkItem>(`${path}/${item.id}/${endpoint}`, {
        token, method: "PATCH", body,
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
    setRouting({});
    setOffset(next);
  }

  return (
    <section className="panel">
      <h2>{admin ? "All reports" : "Assigned tasks"}</h2>
      {admin && <label className="overdue-filter">
        <input type="checkbox" checked={overdueOnly} disabled={Boolean(busy)} onChange={(event) => {
          changePage(0);
          setOverdueOnly(event.target.checked);
        }} />
        Overdue only
      </label>}
      {error ? (
        <><p role="alert" className="error">{error}</p><button className="secondary" onClick={() => {
          setError("");
          setReload((value) => value + 1);
        }}>Try again</button></>
      ) : !items ? <p role="status">Loading reports…</p> : (
        <>
          {items.length === 0 && <p>{offset ? "No more reports." : overdueOnly ? "No overdue reports." : admin ? "No reports have been submitted." : "No tasks are assigned to you."}</p>}
          {admin && staff.length === 0 && <p>Create a staff account to assign reports.</p>}
          {admin && (
            <DepartmentManagement departments={departments} staff={staff} token={token} expire={expire}
              onDepartment={(department) => setDepartments((current) =>
                [...current.filter((item) => item.id !== department.id), department]
                  .sort((a, b) => a.name.localeCompare(b.name)))}
              onMembership={(member) => setStaff((current) =>
                current.map((option) => option.id === member.id ? member : option))}
            />
          )}
          <ul className="reports">
            {items.map((item) => {
              const department = routing[item.id] ?? item.department_id ?? "";
              const eligibleStaff = staff.filter((option) => (option.department_id ?? "") === department);
              const currentStaff = eligibleStaff.find((option) => option.id === item.assigned_staff_id);
              const due = item.resolution_due_at ? new Date(item.resolution_due_at) : null;
              const overdue = item.status !== "resolved" && due !== null && due.getTime() <= now;
              return (
              <li key={item.id}>
                <details name="work-report" onToggle={(event) => {
                  if (event.currentTarget.open) setOpenId(item.id);
                  else setOpenId((id) => id === item.id ? "" : id);
                }}>
                  <summary>
                    <span>{item.title}</span>
                    <span className="work-status">
                      {overdue && <span className="status overdue-status">Overdue</span>}
                      <span className="status" data-status={item.status}>{item.status.replaceAll("_", " ")}</span>
                    </span>
                  </summary>
                  <p className="report-description">{item.description}</p>
                  <p className="report-meta">{item.category} · {item.latitude}, {item.longitude}</p>
                  {due && <p className="report-meta">Resolution deadline {due.toLocaleString()}</p>}
                  {openId === item.id && item.has_photo && <ReportPhoto id={item.id} token={token} />}
                  {openId === item.id && item.has_resolution_photo && (
                    <ReportPhoto id={item.id} token={token} kind="resolution" />
                  )}
                  {admin && item.assigned_staff_id && (
                    <p>Assigned to {staff.find((option) => option.id === item.assigned_staff_id)?.full_name ?? "staff"}</p>
                  )}
                  {admin && item.department_id && (
                    <p>Department: {departments.find((option) => option.id === item.department_id)?.name}</p>
                  )}
                  {admin && staff.length > 0 && ["submitted", "assigned"].includes(item.status) && (
                    <form className="work-form" onSubmit={(event) => update(event, item)}>
                      <label>Report department
                        <select name="department" value={department} onChange={(event) =>
                          setRouting({ ...routing, [item.id]: event.target.value })}>
                          <option value="" disabled={Boolean(item.department_id)}>No department</option>
                          <DepartmentOptions departments={departments} />
                        </select>
                      </label>
                      <label>Staff member
                        <select key={`${department}:${eligibleStaff.map((option) => option.id).join(",")}`} name="staff" required
                          defaultValue={currentStaff?.id ?? ""}>
                          <option value="" disabled>Choose a staff member</option>
                          {eligibleStaff.map((option) => <option key={option.id} value={option.id}>{option.full_name}</option>)}
                        </select>
                      </label>
                      {eligibleStaff.length === 0 && <p>No staff members in this department.</p>}
                      <button className="primary" disabled={Boolean(busy) || eligibleStaff.length === 0}>{item.assigned_staff_id ? "Update assignment" : "Assign report"}</button>
                    </form>
                  )}
                  {!admin && ["assigned", "in_progress"].includes(item.status) && (
                    <form className="work-form" onSubmit={(event) => update(event, item)}>
                      <label>Public progress note<textarea name="note" rows={3} required maxLength={1000} /></label>
                      {item.status === "in_progress" && (
                        <label>Resolution photo (optional)
                          <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" />
                          <span className="field-help">JPEG, PNG, or WebP. Up to 5 MB.</span>
                        </label>
                      )}
                      <button className="primary" disabled={Boolean(busy)}>{item.status === "assigned" ? "Start work" : "Resolve report"}</button>
                    </form>
                  )}
                </details>
              </li>
              );
            })}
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
