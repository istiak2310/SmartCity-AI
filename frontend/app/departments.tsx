import { useState, type FormEvent } from "react";
import { ApiError, errorMessage, request } from "./api";

export type Department = { id: string; name: string; sla_hours: number | null };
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

  async function save(event: FormEvent<HTMLFormElement>, action: "create" | "membership" | "sla") {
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
      }
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) expire();
      else setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="department-management">
      <summary>Manage departments</summary>
      <div className="filter-fields">
        <form onSubmit={(event) => save(event, "create")}>
          <label>New department<input name="name" maxLength={100} required placeholder="Roads" /></label>
          <button className="secondary" disabled={busy}>Create department</button>
        </form>
        <form onSubmit={(event) => save(event, "membership")}>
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
      </div>
      {error && <p role="alert" className="error">{error}</p>}
      {notice && <p role="status" className="success">{notice}</p>}
    </details>
  );
}
