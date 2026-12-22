# Smart City AI citizen portal

Complete the [backend setup](../backend/README.md) and start FastAPI on port 8000. Open a separate PowerShell terminal in `frontend` and run:

```powershell
npm.cmd ci
npm.cmd run dev
```

Open `http://localhost:3000`, create a citizen account with fictional details, and submit a report. Select the location on the map or enter latitude and longitude manually. The report appears under **My Reports**. The session survives a reload in the same tab and expires with the backend access token.

The frontend proxies API calls to `http://127.0.0.1:8000`. If you run FastAPI elsewhere, set `SMARTCITY_API_ORIGIN` in `frontend/.env.local` before starting or building Next.js.

If Windows reserves port 8000, start FastAPI with `--port 8100` and set `SMARTCITY_API_ORIGIN=http://127.0.0.1:8100` in `.env.local`. Restart Next.js after changing the API origin. The browser still uses port 3000.

Run `npm.cmd run build` to check the production build.
