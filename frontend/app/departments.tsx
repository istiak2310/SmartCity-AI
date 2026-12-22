import { useState, type FormEvent } from "react";
import { ApiError, errorMessage, request } from "./api";

export type Department = {
  id: string; name: string; sla_hours: number | null;
  min_latitude: number | null; max_latitude: number | null; min_longitude: number | null; max_longitude: number | null;
};
export type StaffOption = { id: string; full_name: string; department_id: string | null };

export function DepartmentOptions({ departments }: { departments: Department[] }) {
  return departments.map(({ id, name }) => <option key={id} value={id}>{name}</option>);
}

export function DepartmentManagement({
  departments, staff, token, onDepartment, onMembership, expire,
}: {
  departments: Department[];
  staff: StaffOption[];
  token: string;
  onDepartment: (department: Department) => void;
  onMembership: (member: StaffOption) => void;
  expire: () => void;
}) {
  const [staffId, setStaffId] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const member = staff.find((option) => option.id === staffId);
  const department = departments.find((option) => option.id === departmentId);

  async function save(event: FormEvent<HTMLFormElement>, action: "create" | "membership" | "sla" | "area") {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (action === "create") {
        const department = await request<Department>("/admin/departments", {
          token, body: { name: data.get("name") },
        });
        onDepartment(department);
        form.reset();
        setNotice(`${department.name} created.`);
      } else if (action === "membership" && member) {
        const updated = await request<StaffOption>(`/admin/staff/${member.id}/department`, {
          token, method: "PATCH", body: { department_id: data.get("department") || null },
        });
        onMembership(updated);
        setNotice(`Department updated for ${updated.full_name}.`);
      } else if (action === "sla" && department) {
        const hours = data.get("hours");
        const updated = await request<Department>(`/admin/departments/${department.id}/sla`, {
          token, method: "PATCH", body: { sla_hours: hours ? Number(hours) : null },
        });
        onDepartment(updated);
        setNotice(`Resolution target updated for ${updated.name}.`);
      } else if (action === "area") {
        const updated = await request<Department>(`/admin/departments/${data.get("area_department")}/area`, {
          token, method: "PATCH", body: {
            min_latitude: Number(data.get("min_latitude")), max_latitude: Number(data.get("max_latitude")),
            min_longitude: Number(data.get("min_longitude")), max_longitude: Number(data.get("max_longitude")),
          },
        });
        onDepartment(updated);
        setNotice(`Service area updated for ${updated.name}.`);
      }
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) expire();
      else setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="department-management" id="departments">
      <div className="department-grid">
        {departments.map((item) => (
          <article className="panel department-card" key={item.id}>
            <div className="panel-symbol" aria-hidden="true">▥</div>
            <h2>{item.name}</h2>
            <dl><div><dt>Staff members</dt><dd>{staff.filter((person) => person.department_id === item.id).length}</dd></div>
              <div><dt>Resolution target</dt><dd>{item.sla_hours ? `${item.sla_hours}h` : "Unset"}</dd></div>
              <div><dt>Service area</dt><dd>{item.min_latitude === null ? "Unset" : "Configured"}</dd></div></dl>
          </article>
        ))}
      </div>
      <h2 className="settings-heading">Manage departments</h2>
      <div className="filter-fields">
        <form onSubmit={(event) => save(event, "create")}>
          <h3>Create department</h3>
          <label>New department<input name="name" maxLength={100} required placeholder="Roads" /></label>
          <button className="secondary" disabled={busy}>Create department</button>
        </form>
        <form onSubmit={(event) => save(event, "membership")}>
          <h3>Staff membership</h3>
          <label>Staff member
            <select required value={staffId} onChange={(event) => setStaffId(event.target.value)} disabled={busy || staff.length === 0}>
              <option value="">Choose a staff member</option>
              {staff.map((option) => <option key={option.id} value={option.id}>{option.full_name}</option>)}
            </select>
          </label>
          <label>Staff department
            <select name="department" key={`${staffId}:${member?.department_id ?? ""}`} defaultValue={member?.department_id ?? ""} disabled={!member || busy}>
              <option value="">No department</option>
              <DepartmentOptions departments={departments} />
            </select>
          </label>
          <button className="secondary" disabled={!member || busy}>Save membership</button>
        </form>
        <form onSubmit={(event) => save(event, "sla")}>
          <h3>Resolution targets</h3>
          <label>Department for resolution target
            <select required value={departmentId} disabled={busy || departments.length === 0}
              onChange={(event) => setDepartmentId(event.target.value)}>
              <option value="">Choose a department</option>
              <DepartmentOptions departments={departments} />
            </select>
          </label>
          <label>Resolution target (hours)
            <input key={`${departmentId}:${department?.sla_hours ?? ""}`} name="hours" type="number" min={1} max={720}
              step={1} defaultValue={department?.sla_hours ?? ""} disabled={!department || busy}
              aria-describedby="sla-help" />
          </label>
          <p className="field-help" id="sla-help">Leave blank to disable deadlines on future assignments.</p>
          <button className="secondary" disabled={!department || busy}>Save resolution target</button>
        </form>
        <form onSubmit={(event) => save(event, "area")}>
          <h3>Service area</h3>
          <label>Department<select name="area_department" required defaultValue="">
            <option value="" disabled>Choose a department</option><DepartmentOptions departments={departments} />
          </select></label>
          <div className="coordinates">
            <label>South latitude<input name="min_latitude" type="number" step="any" min={-90} max={90} required /></label>
            <label>North latitude<input name="max_latitude" type="number" step="any" min={-90} max={90} required /></label>
            <label>West longitude<input name="min_longitude" type="number" step="any" min={-180} max={180} required /></label>
            <label>East longitude<input name="max_longitude" type="number" step="any" min={-180} max={180} required /></label>
          </div>
          <button className="secondary" disabled={busy || departments.length === 0}>Save service area</button>
        </form>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {notice && <p role="status" className="success">{notice}</p>}
    </section>
  );
}
