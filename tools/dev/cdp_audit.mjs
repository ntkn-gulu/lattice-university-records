// Dev helper (not part of the app): visit pages in headless Edge as each
// role and report JS errors, CSP violations, failed resources and pages
// wider than the window.   node tools/dev/cdp_audit.mjs
import { spawn } from "node:child_process";
import os from "node:os";
import path from "node:path";

const BASE = "http://127.0.0.1:5000";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const PORT = 9700 + Math.floor(Math.random() * 200);
const PAGES = {
  "": ["/login"],
  "stu.an": ["/", "/me", "/courses", "/courses/IS101", "/students", "/students/523H0101"],
  "lec.tuan": ["/", "/courses", "/courses/IS101", "/students", "/students/523H0101", "/students/523H0101/grades", "/courses/SE301"],
  "registrar.hoa": ["/", "/students", "/students/523H0101", "/courses", "/courses/IS101", "/audit"],
  "auditor.minh": ["/", "/audit", "/policy", "/users"],
  "admin.linh": ["/", "/users", "/policy", "/students"],
  "ta.khoa": ["/", "/me", "/courses/IS101"],
  "dr.lan": ["/", "/courses/WEB202"],
};
const MODES = [{ name: "desktop", w: 1440, h: 900, dark: false }, { name: "dark", w: 1440, h: 900, dark: true },
               { name: "mobile", w: 390, h: 844, dark: false }];

const edge = spawn(EDGE, ["--headless=new", `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${path.join(os.tmpdir(), "lattice-audit-" + Date.now())}`, "--no-first-run", "about:blank"]);
edge.stderr.on("data", () => {});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let tab;
for (let i = 0; i < 150 && !tab; i++) {
  try { tab = await (await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: "PUT" })).json(); } catch { await sleep(200); }
}
const ws = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let id = 0; const pending = new Map(); const events = [];
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); return; }
  if (m.method) events.push(m);
});
const send = (method, params = {}) => new Promise((r) => { const n = ++id; pending.set(n, r); ws.send(JSON.stringify({ id: n, method, params })); });
const evaluate = async (expression) => (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result?.result?.value;

await send("Page.enable"); await send("Runtime.enable"); await send("Log.enable"); await send("Network.enable");
const problems = [];

async function visit(url, label) {
  events.length = 0;
  await send("Page.navigate", { url });
  await sleep(2200);
  const mainStatus = events.find((e) => e.method === "Network.responseReceived" && e.params.type === "Document")?.params.response.status;
  for (const e of events) {
    if (e.method === "Runtime.exceptionThrown")
    {
      const d = e.params.exceptionDetails;
      problems.push(`${label} JS exception: ${(d.exception?.description || d.text).split("\n").slice(0, 3).join(" | ")} @ ${d.url || "?"}:${d.lineNumber}`);
    }
    if (e.method === "Runtime.consoleAPICalled" && ["error", "warning"].includes(e.params.type)) problems.push(`${label} console.${e.params.type}: ${e.params.args.map((a) => a.value ?? a.description).join(" ")}`);
    if (e.method === "Log.entryAdded" && ["error", "warning"].includes(e.params.entry.level)) problems.push(`${label} log: ${e.params.entry.text}`);
    if (e.method === "Network.responseReceived" && e.params.type !== "Document" && e.params.response.status >= 400 && !e.params.response.url.includes("/audit?")) problems.push(`${label} ${e.params.response.status} ${e.params.response.url}`);
    if (e.method === "Network.loadingFailed" && !e.params.canceled) problems.push(`${label} load failed: ${e.params.errorText}`);
  }
  const layout = await evaluate(`(() => ({ overflow: document.documentElement.scrollWidth - window.innerWidth,
      csp: window.__csp || [], title: document.title }))()`);
  if (layout && layout.overflow > 1) problems.push(`${label} horizontal overflow ${layout.overflow}px`);
  return mainStatus;
}

for (const mode of MODES) {
  await send("Emulation.setDeviceMetricsOverride", { width: mode.w, height: mode.h, deviceScaleFactor: 1, mobile: mode.name === "mobile" });
  for (const [user, pages] of Object.entries(PAGES)) {
    await visit(`${BASE}/login`, `[${mode.name}] logout`);
    await evaluate(`(() => { const f=document.querySelector('form[action="/logout"]'); if (f) f.submit(); return 1; })()`);
    await sleep(800);
    await visit(`${BASE}/login`, `[${mode.name}] login`);
    await evaluate(`(() => { try { localStorage.setItem('lattice-theme', '${mode.dark ? "dark" : "light"}'); } catch (e) {} return 1; })()`);
    if (user) {
      await evaluate(`(() => { document.querySelector('#username').value='${user}'; document.querySelector('#password').value='Lattice#2026'; document.querySelector('.login-form').submit(); return 1; })()`);
      await sleep(1500);
    }
    for (const page of pages) {
      const status = await visit(`${BASE}${page}`, `[${mode.name}] ${user || "anon"} ${page}`);
      console.log(`${mode.name.padEnd(8)} ${(user || "anon").padEnd(14)} ${String(status).padEnd(4)} ${page}`);
    }
  }
}
console.log("\n=== problems ===");
console.log(problems.length ? [...new Set(problems)].join("\n") : "none");
ws.close();
spawn("taskkill", ["/PID", String(edge.pid), "/T", "/F"], { stdio: "ignore" });
