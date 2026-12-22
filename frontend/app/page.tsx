"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import dynamic from "next/dynamic";
import { ApiError, errorMessage, request, type Profile, type Report } from "./api";
import { History, Workspace } from "./workspace";
import { ReportPhoto } from "./report-photo";
import { Overview } from "./overview";
import { NotificationInbox, useNotificationInbox } from "./notifications";
import { CategorySuggestion } from "./category-suggestion";
import { DuplicateMatches, type DuplicateResults } from "./duplicate-matches";
import { ImageSuggestion } from "./triage-review";
import { Analytics } from "./analytics";
import { ReportVideo } from "./report-video";
import { CityAssistant } from "./city-assistant";

const tokenKey = "smartcity-access-token";
const pageSize = 20;
const defaultCategories = ["Road damage", "Garbage or waste", "Water leak", "Blocked drain", "Broken streetlight", "Other"];
const emptyFilters = { q: "", status: "", category: "", sort: "newest" };
const LocationMap = dynamic(() => import("./location-map"), {
  ssr: false,
  loading: () => <p role="status">Loading map…</p>,
});
const CityMap = dynamic(() => import("./city-map"), { ssr: false, loading: () => <p>Loading report map…</p> });
type View = "overview" | "new" | "reports" | "departments" | "notifications" | "map" | "analytics" | "assistant";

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
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [filters, setFilters] = useState(emptyFilters);
  const [view, setView] = useState<View>("overview");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("");
  const [categories, setCategories] = useState(defaultCategories);
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [duplicateCheck, setDuplicateCheck] = useState<{ key: string; results: DuplicateResults }>();
  const [duplicateCheckUnavailable, setDuplicateCheckUnavailable] = useState(false);
  const duplicateKey = JSON.stringify([title, description, Number(latitude), Number(longitude)]);
  const duplicateWarning = duplicateCheck?.key === duplicateKey ? duplicateCheck.results : undefined;

  function navigate(next: View) {
    setView(next);
    if (next === "reports") setRefresh((previous) => previous + 1);
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  const selectLocation = useCallback((lat: string, lng: string) => {
    setLatitude(lat);
    setLongitude(lng);
  }, []);

  const signOut = useCallback((message = "") => {
    sessionStorage.removeItem(tokenKey);
    setToken("");
    setProfile(undefined);
    setReports([]);
    setOffset(0);
    setFilters(emptyFilters);
    setSubmitError("");
    setCreated(undefined);
    setHistoryId("");
    selectLocation("", "");
    setRegistering(false);
    setView("overview");
    setTitle("");
    setDescription("");
    setCategory("");
    setPhotoFile(null);
    setDuplicateCheck(undefined);
    setDuplicateCheckUnavailable(false);
    setAuthError(message);
  }, [selectLocation]);
  const expire = useCallback(() => signOut("Your session expired. Please sign in again."), [signOut]);
  const inbox = useNotificationInbox(token, view === "notifications", expire);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    request<string[]>("/categories", { token, signal: controller.signal })
      .then((values) => { if (!controller.signal.aborted) setCategories(values); })
      .catch((failure) => { if (failure instanceof ApiError && failure.status === 401) expire(); });
    return () => controller.abort();
  }, [token, expire]);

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
    const params = new URLSearchParams({ limit: String(pageSize), offset: String(offset), sort: filters.sort });
    for (const key of ["q", "status", "category"] as const) {
      if (filters[key]) params.set(key, filters[key]);
    }
    request<Report[]>(`/complaints/my?${params}`, { token, signal: controller.signal })
      .then((items) => { if (!controller.signal.aborted) setReports(items); })
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 401) signOut("Your session expired. Please sign in again.");
        else setListError(errorMessage(error));
      })
      .finally(() => { if (!controller.signal.aborted) setListBusy(false); });
    return () => controller.abort();
  }, [token, offset, refresh, profile?.role, signOut, filters]);

  function filterReports(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setOffset(0);
    setHistoryId("");
    setFilters({
      q: String(data.get("q")).trim(),
      status: String(data.get("status")),
      category: String(data.get("category")),
      sort: String(data.get("sort")),
    });
  }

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
      const details = {
        title: data.get("title"),
        description: data.get("description"),
        category: data.get("category"),
        latitude: Number(data.get("latitude")),
        longitude: Number(data.get("longitude")),
      };
      const photo = data.get("photo");
      const video = data.get("video");
      if (photo instanceof File && photo.name && photo.size > 5 * 1024 * 1024) {
        setSubmitError("Photo must be 5 MB or smaller.");
        return;
      }
      setDuplicateCheckUnavailable(false);
      const checkKey = JSON.stringify([details.title, details.description, details.latitude, details.longitude]);
      if (duplicateCheck?.key !== checkKey) {
        try {
          const results = await request<DuplicateResults>("/ai/check-duplicates", {
            token, body: { title: details.title, description: details.description,
              latitude: details.latitude, longitude: details.longitude },
          });
          if (results.matches.length > 0) {
            setDuplicateCheck({ key: checkKey, results });
            return;
          }
        } catch (failure) {
          if (failure instanceof ApiError && failure.status === 401) throw failure;
          setDuplicateCheckUnavailable(true);
        }
      }
      let report: Report;
      if (video instanceof File && video.name) {
        if (video.size > 5 * 1024 * 1024 || video.size + (photo instanceof File ? photo.size : 0) > 8 * 1024 * 1024) {
          setSubmitError("Video must be 5 MB or smaller. Combined media must be 8 MB or smaller.");
          return;
        }
        const upload = new FormData();
        upload.set("report", JSON.stringify(details));
        upload.set("video", video);
        if (photo instanceof File && photo.name) upload.set("photo", photo);
        report = await request<Report>("/complaints/with-media", { token, body: upload });
      } else if (photo instanceof File && photo.name) {
        const upload = new FormData();
        upload.set("report", JSON.stringify(details));
        upload.set("photo", photo);
        report = await request<Report>("/complaints/with-photo", { token, body: upload });
      } else {
        report = await request<Report>("/complaints", { token, body: details });
      }
      form.reset();
      setTitle("");
      setDescription("");
      setCategory("");
      setPhotoFile(null);
      setDuplicateCheck(undefined);
      selectLocation("", "");
      setCreated(report);
      setOffset(0);
      setFilters(emptyFilters);
      setRefresh((previous) => previous + 1);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) signOut("Your session expired. Please sign in again.");
      else setSubmitError(errorMessage(error));
    } finally {
      setSubmitBusy(false);
    }
  }

  return (
    <div className={profile ? "portal-shell" : "public-shell"}>
      <header className="site-header">
        <div className="shell header-content">
          <a className="brand" href="/"><span className="brand-mark" aria-hidden="true" />Smart City AI</a>
          {profile && (
            <nav aria-label="SmartCity portal">
              <span className="nav-label">Workspace</span>
              <button className="nav-link" aria-current={view === "overview" ? "page" : undefined} onClick={() => navigate("overview")}>
                <span aria-hidden="true" className="nav-icon">▦</span>Overview
              </button>
              {profile.role === "citizen" && (
                <button className="nav-link" aria-current={view === "new" ? "page" : undefined} onClick={() => navigate("new")}>
                  <span aria-hidden="true" className="nav-icon">+</span>Report an issue
                </button>
              )}
              <button className="nav-link" aria-current={view === "reports" ? "page" : undefined} onClick={() => navigate("reports")}>
                <span aria-hidden="true" className="nav-icon">≡</span>
                {profile.role === "citizen" ? "My Reports" : profile.role === "admin" ? "All reports" : "Assigned tasks"}
              </button>
              {profile.role === "admin" && (
                <button className="nav-link" aria-current={view === "departments" ? "page" : undefined} onClick={() => navigate("departments")}>
                  <span aria-hidden="true" className="nav-icon">▥</span>Departments
                </button>
              )}
              <button className="nav-link" aria-current={view === "notifications" ? "page" : undefined} onClick={() => navigate("notifications")}>
                <span aria-hidden="true" className="nav-icon">•</span>Notifications
                {inbox.unread > 0 && <span className="notification-count" aria-label={`${inbox.unread} unread`}>{inbox.unread}</span>}
              </button>
              <button className="nav-link" aria-current={view === "map" ? "page" : undefined} onClick={() => navigate("map")}>Report map</button>
              {profile.role === "admin" && <button className="nav-link" aria-current={view === "analytics" ? "page" : undefined}
                onClick={() => navigate("analytics")}>Analytics</button>}
              <button className="nav-link" aria-current={view === "assistant" ? "page" : undefined} onClick={() => navigate("assistant")}>City assistant</button>
            </nav>
          )}
          {profile && (
            <div className="account">
              <div className="account-profile">
                <span className="avatar" aria-hidden="true">{profile.full_name.trim().slice(0, 1).toUpperCase()}</span>
                <div><strong>{profile.full_name}</strong><span className="account-role">{profile.role}</span></div>
              </div>
              <button className="secondary" disabled={submitBusy} onClick={() => signOut()}>Sign out</button>
            </div>
          )}
        </div>
      </header>
      <main className="shell">
        {starting ? <p role="status">Checking your session…</p> : profile ? (
          <>
            <div className="workspace-heading">
              <div>
                <p className="workspace-context">{profile.role === "admin" ? "Administration" : profile.role === "staff" ? "Staff workspace" : "Citizen workspace"}</p>
                <h1>{view === "overview" ? "Overview" : view === "new" ? "Report an issue" : view === "departments" ? "Departments" :
                  view === "notifications" ? "Notifications" : view === "map" ? "Report map" : view === "analytics" ? "Analytics" : view === "assistant" ? "City assistant" :
                  profile.role === "citizen" ? "My Reports" : profile.role === "admin" ? "All reports" : "Assigned tasks"}</h1>
                {view === "overview" && <p>Welcome back, {profile.full_name}.</p>}
              </div>
              {profile.role === "citizen" && view !== "new" && (
                <button className="primary new-report-button" onClick={() => navigate("new")}>+ New report</button>
              )}
            </div>
            {view === "overview" && <Overview token={token} role={profile.role} expire={expire}
              openReports={() => navigate("reports")} newReport={() => navigate("new")} />}
            {view === "notifications" && <NotificationInbox inbox={inbox} />}
            {view === "map" && <CityMap token={token} expire={expire} />}
            {view === "analytics" && profile.role === "admin" && <Analytics token={token} expire={expire} />}
            {view === "assistant" && <CityAssistant token={token} role={profile.role} expire={expire} />}
            {profile.role !== "citizen" && (view === "reports" || view === "departments") && (
              <Workspace role={profile.role} token={token} expire={expire} departmentsView={view === "departments"}
                categories={categories} onCategory={(name) => setCategories((current) => [...current, name].sort())} />
            )}
            {profile.role === "citizen" && <div className="citizen-views">
              <section className="report-entry" id="new-report" hidden={view !== "new"}>
                <form onSubmit={submitReport} className="report-entry-form">
                  <section className="panel">
                  <div className="panel-heading"><h2>Issue details</h2><span className="panel-symbol" aria-hidden="true">+</span></div>
                  <div className="field-stack">
                  <label>Title<input name="title" required maxLength={200} placeholder="Pothole outside the school"
                    value={title} disabled={submitBusy} onChange={(event) => setTitle(event.target.value)} /></label>
                  <label>Category
                    <select name="category" required value={category} disabled={submitBusy} onChange={(event) => setCategory(event.target.value)}>
                      <option value="" disabled>Choose a category</option>
                      {categories.map((category) => <option key={category}>{category}</option>)}
                    </select>
                  </label>
                  <label>Description<textarea name="description" required maxLength={5000} rows={4} placeholder="Describe what happened and where…"
                    value={description} disabled={submitBusy} onChange={(event) => setDescription(event.target.value)} /></label>
                  <CategorySuggestion token={token} expire={expire} title={title} description={description}
                    disabled={submitBusy} onApply={setCategory} />
                  <label>Photo (optional)
                    <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" disabled={submitBusy} aria-describedby="photo-help"
                      onChange={(event) => setPhotoFile(event.target.files?.[0] ?? null)} />
                  </label>
                  <p className="field-help" id="photo-help">JPEG, PNG, or WebP. Up to 5 MB.</p>
                  <ImageSuggestion photo={photoFile} token={token} expire={expire} apply={setCategory} />
                  <label>Video (optional)<input name="video" type="file" accept="video/mp4,video/webm" disabled={submitBusy} /></label>
                  <p className="field-help">MP4 or WebM. Up to 5 MB, with a combined photo and video limit of 8 MB.</p>
                  </div>
                  </section>
                  <section className="panel">
                  <fieldset className="location-fields" disabled={submitBusy}>
                    <legend>Location</legend>
                    {view === "new" && <LocationMap latitude={latitude} longitude={longitude} onSelect={selectLocation} />}
                    <div className="coordinates">
                      <label>Latitude<input name="latitude" type="number" step="any" min={-90} max={90} required value={latitude} onChange={(event) => setLatitude(event.target.value)} placeholder="23.8103" /></label>
                      <label>Longitude<input name="longitude" type="number" step="any" min={-180} max={180} required value={longitude} onChange={(event) => setLongitude(event.target.value)} placeholder="90.4125" /></label>
                    </div>
                  </fieldset>
                  </section>
                  <div className="submit-bar panel">
                  {submitError && <p className="error" role="alert">{submitError}</p>}
                  {duplicateWarning && <div className="duplicate-warning" role="status">
                    <strong>Possible duplicate in your reports</strong>
                    <DuplicateMatches results={duplicateWarning} />
                    <button type="button" className="secondary" onClick={() => navigate("reports")}>View My Reports</button>
                  </div>}
                  {duplicateCheckUnavailable && <p className="field-help">The duplicate check was unavailable.</p>}
                  {created && <p className="success" role="status">Report submitted. ID {created.id}. Status: {created.status}. <button type="button" className="inline-link" onClick={() => navigate("reports")}>See My Reports</button>.</p>}
                  <button className="primary" disabled={submitBusy}>{submitBusy ? "Checking and submitting…" : duplicateWarning ? "Submit anyway" : "Submit report"}</button>
                  </div>
                </form>
              </section>
              <section className="panel report-queue" id="my-reports" hidden={view !== "reports"} aria-label="My reports">
                <form className="report-filters" key={JSON.stringify(filters)} onSubmit={filterReports}>
                  <label>Search reports<input name="q" type="search" maxLength={100} defaultValue={filters.q} placeholder="Search title or description" /></label>
                  <div className="filter-fields">
                    <label>Status<select name="status" defaultValue={filters.status}>
                      <option value="">Any status</option>
                      <option value="submitted">Submitted</option>
                      <option value="assigned">Assigned</option>
                      <option value="in_progress">In progress</option>
                      <option value="resolved">Resolved</option>
                    </select></label>
                    <label>Category<select name="category" defaultValue={filters.category}>
                      <option value="">Any category</option>
                      {categories.map((category) => <option key={category}>{category}</option>)}
                    </select></label>
                    <label>Sort by<select name="sort" defaultValue={filters.sort}>
                      <option value="newest">Newest first</option>
                      <option value="oldest">Oldest first</option>
                    </select></label>
                  </div>
                  <button className="secondary">Apply filters</button>
                </form>
                {listBusy ? <p role="status">Loading reports…</p> : listError ? (
                  <><p className="error" role="alert">{listError}</p><button className="secondary" onClick={() => setRefresh((value) => value + 1)}>Try again</button></>
                ) : (
                  <>
                    {reports.length === 0 && <p className="empty-reports">{offset ? "No more reports." : filters.q || filters.status || filters.category ? "No reports match these filters." : "Your submitted reports will appear here."}</p>}
                    <ul className="reports">
                      {reports.map((report) => (
                        <li key={report.id}>
                          <details name="citizen-report" open={historyId === report.id} onToggle={(event) => {
                            if (event.currentTarget.open) setHistoryId(report.id);
                            else setHistoryId((id) => id === report.id ? "" : id);
                          }}>
                            <summary>
                              <span className="report-summary"><strong>{report.title}</strong>
                                <small>{report.category} · {new Date(report.created_at).toLocaleDateString()}</small>
                              </span>
                              <span className="status" data-status={report.status}>{report.status.replaceAll("_", " ")}</span>
                            </summary>
                            <p className="report-description">{report.description}</p>
                            <p className="report-meta">{report.latitude}, {report.longitude}</p>
                            <p className="report-meta">Report ID {report.id}</p>
                            {historyId === report.id && report.has_photo && <ReportPhoto id={report.id} token={token} />}
                            {historyId === report.id && report.has_resolution_photo && (
                              <ReportPhoto id={report.id} token={token} kind="resolution" />
                            )}
                            {historyId === report.id && report.has_video && <ReportVideo id={report.id} token={token} />}
                            {historyId === report.id && <History id={report.id} token={token} followUp={report.status !== "resolved"} />}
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
            </div>}
          </>
        ) : (
          <div className="auth-layout">
            <div className="intro auth-intro">
              <h1>Report local issues</h1>
              <p>Tell us what needs attention and track each report in one place.</p>
              <p className="demo-note">Project demo. Use fictional details and avoid submitting personal information.</p>
            </div>
            <section className="panel" aria-labelledby="auth-heading">
              <h2 id="auth-heading">{registering ? "Create a citizen account" : "Sign in"}</h2>
              <form onSubmit={authenticate}>
                {registering && <label>Full name<input name="full_name" autoComplete="name" required maxLength={120} /></label>}
                <label>Email<input name="email" type="email" autoComplete="email" required maxLength={254} placeholder="you@example.com" /></label>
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
    </div>
  );
}
