"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, errorMessage, request, type Profile, type Report } from "./api";
import { History, Workspace } from "./workspace";

const tokenKey = "smartcity-access-token";
const pageSize = 20;
const categories = ["Road damage", "Garbage or waste", "Water leak", "Blocked drain", "Broken streetlight", "Other"];

export default function CitizenPortal() {
  const [token, setToken] = useState("");
  const [profile, setProfile] = useState<Profile>();
  const [starting, setStarting] = useState(true);
  const [registering, setRegistering] = useState(false);
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState("");
  const [reports, setReports] = useState<Report[]>([]);
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [listBusy, setListBusy] = useState(false);
  const [listError, setListError] = useState("");
  const [submitBusy, setSubmitBusy] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [created, setCreated] = useState<Report>();
  const [historyId, setHistoryId] = useState("");

  const signOut = useCallback((message = "") => {
    sessionStorage.removeItem(tokenKey);
    setToken("");
    setProfile(undefined);
    setReports([]);
    setOffset(0);
    setSubmitError("");
    setCreated(undefined);
    setHistoryId("");
    setRegistering(false);
    setAuthError(message);
  }, []);
  const expire = useCallback(() => signOut("Your session expired. Please sign in again."), [signOut]);

  useEffect(() => {
    const saved = sessionStorage.getItem(tokenKey);
    if (!saved) {
      setStarting(false);
      return;
    }
    const controller = new AbortController();
    request<Profile>("/auth/me", { token: saved, signal: controller.signal })
      .then((user) => {
        if (controller.signal.aborted) return;
        setProfile(user);
        setToken(saved);
      })
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 401) signOut("Your session expired. Please sign in again.");
        else setAuthError(errorMessage(error));
      })
      .finally(() => { if (!controller.signal.aborted) setStarting(false); });
    return () => controller.abort();
  }, [signOut]);

  useEffect(() => {
    if (!token || profile?.role !== "citizen") return;
    const controller = new AbortController();
    setListBusy(true);
    setListError("");
    request<Report[]>(`/complaints/my?limit=${pageSize}&offset=${offset}`, { token, signal: controller.signal })
      .then((items) => { if (!controller.signal.aborted) setReports(items); })
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 401) signOut("Your session expired. Please sign in again.");
        else setListError(errorMessage(error));
      })
      .finally(() => { if (!controller.signal.aborted) setListBusy(false); });
    return () => controller.abort();
  }, [token, offset, refresh, profile?.role, signOut]);

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const credentials = { email: String(data.get("email")).trim(), password: String(data.get("password")) };
    setAuthBusy(true);
    setAuthError("");
    try {
      if (registering) {
        await request("/auth/register", { body: { ...credentials, full_name: String(data.get("full_name")) } });
        setRegistering(false);
      }
      const session = await request<{ access_token: string }>("/auth/login", { body: credentials });
      const user = await request<Profile>("/auth/me", { token: session.access_token });
      sessionStorage.setItem(tokenKey, session.access_token);
      setProfile(user);
      setToken(session.access_token);
    } catch (error) {
      setAuthError(errorMessage(error));
    } finally {
      setAuthBusy(false);
    }
  }

  async function submitReport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setSubmitBusy(true);
    setSubmitError("");
    setCreated(undefined);
    try {
      const report = await request<Report>("/complaints", {
        token,
        body: {
          title: data.get("title"),
          description: data.get("description"),
          category: data.get("category"),
          latitude: Number(data.get("latitude")),
          longitude: Number(data.get("longitude")),
        },
      });
      form.reset();
      setCreated(report);
      setOffset(0);
      setRefresh((previous) => previous + 1);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) signOut("Your session expired. Please sign in again.");
      else setSubmitError(errorMessage(error));
    } finally {
      setSubmitBusy(false);
    }
  }

  return (
    <>
      <header className="site-header">
        <div className="shell header-content">
          <a className="brand" href="/">SmartCity AI</a>
          {profile && (
            <nav aria-label="SmartCity portal">
              {profile.role === "citizen" && (
                <><a href="#new-report">Report an issue</a><a href="#my-reports">My Reports</a></>
              )}
              <button className="secondary" disabled={submitBusy} onClick={() => signOut()}>Sign out</button>
            </nav>
          )}
        </div>
      </header>
      <main className="shell">
        {starting ? <p role="status">Checking your session…</p> : profile && profile.role !== "citizen" ? (
          <>
            <div className="intro">
              <h1>{profile.role === "admin" ? "Administrator workspace" : "Staff workspace"}</h1>
              <p>Signed in as {profile.full_name}</p>
            </div>
            <Workspace role={profile.role} token={token} expire={expire} />
          </>
        ) : profile ? (
          <>
            <div className="intro">
              <h1>Welcome, {profile.full_name}</h1>
              <p>Report an issue in your neighborhood and track its progress.</p>
            </div>
            <div className="dashboard">
              <section className="panel" id="new-report" aria-labelledby="new-heading">
                <h2 id="new-heading">Report an issue</h2>
                <form onSubmit={submitReport}>
                  <label>Title<input name="title" required maxLength={200} placeholder="Pothole outside the school" /></label>
                  <label>Category
                    <select name="category" required defaultValue="">
                      <option value="" disabled>Choose a category</option>
                      {categories.map((category) => <option key={category}>{category}</option>)}
                    </select>
                  </label>
                  <label>Description<textarea name="description" required maxLength={5000} rows={4} /></label>
                  <fieldset>
                    <legend>Location</legend>
                    <div className="coordinates">
                      <label>Latitude<input name="latitude" type="number" step="any" min={-90} max={90} required placeholder="23.8103" /></label>
                      <label>Longitude<input name="longitude" type="number" step="any" min={-180} max={180} required placeholder="90.4125" /></label>
                    </div>
                  </fieldset>
                  {submitError && <p className="error" role="alert">{submitError}</p>}
                  {created && <p className="success" role="status">Report submitted. <a href="#my-reports">See My Reports</a>.</p>}
                  <button className="primary" disabled={submitBusy}>{submitBusy ? "Submitting…" : "Submit report"}</button>
                </form>
              </section>
              <section className="panel" id="my-reports" aria-labelledby="reports-heading">
                <h2 id="reports-heading">My Reports</h2>
                {listBusy ? <p role="status">Loading reports…</p> : listError ? (
                  <><p className="error" role="alert">{listError}</p><button className="secondary" onClick={() => setRefresh((value) => value + 1)}>Try again</button></>
                ) : (
                  <>
                    {reports.length === 0 && <p>{offset ? "No more reports." : "Your submitted reports will appear here."}</p>}
                    <ul className="reports">
                      {reports.map((report) => (
                        <li key={report.id}>
                          <details name="citizen-report" onToggle={(event) => {
                            if (event.currentTarget.open) setHistoryId(report.id);
                            else setHistoryId((id) => id === report.id ? "" : id);
                          }}>
                            <summary><span>{report.title}</span><span className="status">{report.status.replaceAll("_", " ")}</span></summary>
                            <p className="report-description">{report.description}</p>
                            <p className="report-meta">{report.category} · {new Date(report.created_at).toLocaleDateString()}</p>
                            <p className="report-meta">{report.latitude}, {report.longitude}</p>
                            <p className="report-meta">Report ID {report.id}</p>
                            {historyId === report.id && <History id={report.id} token={token} />}
                          </details>
                        </li>
                      ))}
                    </ul>
                    {(offset > 0 || reports.length === pageSize) && (
                      <div className="pagination">
                        <button className="secondary" disabled={offset === 0} onClick={() => setOffset(offset - pageSize)}>Previous</button>
                        <button className="secondary" disabled={reports.length < pageSize} onClick={() => setOffset(offset + pageSize)}>Next</button>
                      </div>
                    )}
                  </>
                )}
              </section>
            </div>
          </>
        ) : (
          <div className="auth-layout">
            <div className="intro">
              <h1>Report local issues</h1>
              <p>Tell us what needs attention and track each report in one place.</p>
              <p className="demo-note">Project demo. Use fictional details and avoid submitting personal information.</p>
            </div>
            <section className="panel" aria-labelledby="auth-heading">
              <h2 id="auth-heading">{registering ? "Create a citizen account" : "Sign in"}</h2>
              <form onSubmit={authenticate}>
                {registering && <label>Full name<input name="full_name" autoComplete="name" required maxLength={120} /></label>}
                <label>Email<input name="email" type="email" autoComplete="email" required maxLength={254} /></label>
                <label>Password<input name="password" type="password" autoComplete={registering ? "new-password" : "current-password"} required minLength={registering ? 8 : undefined} maxLength={128} /></label>
                {registering && <p className="field-help">Use at least 8 characters.</p>}
                {authError && <p className="error" role="alert">{authError}</p>}
                <button className="primary" disabled={authBusy}>{authBusy ? "Please wait…" : registering ? "Create account" : "Sign in"}</button>
              </form>
              <button className="text-button" disabled={authBusy} onClick={() => { setRegistering(!registering); setAuthError(""); }}>
                {registering ? "I already have an account" : "Create a citizen account"}
              </button>
            </section>
          </div>
        )}
      </main>
    </>
  );
}
