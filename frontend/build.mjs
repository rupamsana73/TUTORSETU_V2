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
  // Keep Django sessions, CSRF forms, admin and API on the browser's origin.
  routes.push({ src: "/(.*)", dest: backend + "/$1" });
} else {
  // No requests or credentials go to an unconfirmed Render hostname.
  cpSync("frontend/pending.html", out + "/static/index.html");
}
writeFileSync(out + "/config.json", JSON.stringify({ version: 3, routes }));
