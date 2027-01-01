// Vercel Build Output API. Never publish the checkout or Python source.
import { cpSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
const backend = process.env.RENDER_ORIGIN?.trim();
const out = ".vercel/output";
rmSync(out, { recursive: true, force: true });
mkdirSync(out + "/static", { recursive: true });
cpSync("static", out + "/static/static", { recursive: true });
const routes = [{ handle: "filesystem" }];
if (backend) {
  cpSync("frontend/pwa", out + "/static", { recursive: true });
  if (!/^https:\/\/[a-z0-9-]+\.onrender\.com$/.test(backend)) {
    throw Error("RENDER_ORIGIN must be the HTTPS Render origin without a trailing slash");
  }
  // A static cold-start screen for public browser entry points only.
  // Form submissions, API clients and authentication callbacks go straight through.
  routes.push({
    src: "^/(?:login/|register/(?:student/|parent/|tutor/)?|tutors/|subjects/|locations/|community/|about/|how-it-works/|become-a-tutor/)?$",
    methods: ["GET"],
    has: [{ type: "header", key: "sec-fetch-dest", value: "document" }],
    missing: [{ type: "cookie", key: "ts_recent" }, { type: "query", key: "__ts_direct" }],
    headers: { "Cache-Control": "private, no-store" },
    dest: "/launch.html"
  });
  // Keep Django sessions, CSRF forms, admin and API on the browser's origin.
  routes.push({ src: "/(.*)", dest: backend + "/$1" });
} else {
  // No requests or credentials go to an unconfirmed Render hostname.
  cpSync("frontend/pending.html", out + "/static/index.html");
}
writeFileSync(out + "/config.json", JSON.stringify({ version: 3, routes }));
