// Take the README pictures from docs/index.html with Microsoft Edge (Node 22 or later):
//   node tools/take_pictures.mjs
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const EDGE = process.env.EDGE ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const PORT = 9337, OUT = resolve("docs/images");
// name, element to start at, element to end at, button to press first
const PICTURES = [
  ["opening-balances", "#mistakes", "#checks", "#mistakes-0"],
  ["pay-lines", "#filter", "#pay", "#filter-0"],
  ["job-titles", "#bars", "#bars", ""],
  ["pay-test", "#polbars", "#polbars", ""],
];
mkdirSync(OUT, { recursive: true });
const edge = spawn(EDGE, ["--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${mkdtempSync(join(tmpdir(), "pictures-"))}`, "--hide-scrollbars", "about:blank"]);
try {
  let page;
  for (let i = 0; !page && i < 50; i++) {
    await new Promise((r) => setTimeout(r, 200));
    page = await fetch(`http://127.0.0.1:${PORT}/json`).then((r) => r.json()).then((l) => l.find((t) => t.type === "page")).catch(() => null);
  }
  const socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((r) => (socket.onopen = r));
  let id = 0;
  const waiting = new Map();
  socket.onmessage = (m) => { const d = JSON.parse(m.data); waiting.get(d.id)?.(d.result); };
  const send = (method, params = {}) => new Promise((r) => { waiting.set(++id, r); socket.send(JSON.stringify({ id, method, params })); });
  const run = async (expression) => (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result.value;
  await send("Emulation.setDeviceMetricsOverride", { width: 720, height: 1000, deviceScaleFactor: 2, mobile: false });
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: "light" }] });
  await send("Page.navigate", { url: pathToFileURL(resolve("docs/index.html")).href });
  await new Promise((r) => setTimeout(r, 2500));
  await run("document.fonts.ready.then(() => 1)");
  for (const [name, from, to, press] of PICTURES) {
    const [top, bottom] = await run(`(() => { ${press ? `document.querySelector("${press}").click();` : ""}
      const start = document.querySelector("${from}"), key = start.previousElementSibling;
      const first = key?.classList.contains("key") ? key : start;
      return [first.getBoundingClientRect().top + scrollY, document.querySelector("${to}").getBoundingClientRect().bottom + scrollY]; })()`);
    const clip = { x: 16, y: top - 14, width: 688, height: bottom - top + 28, scale: 1 };
    const { data } = await send("Page.captureScreenshot", { format: "png", clip, captureBeyondViewport: true });
    writeFileSync(join(OUT, `${name}.png`), Buffer.from(data, "base64"));
    console.log(name, Math.round(clip.width), "x", Math.round(clip.height));
  }
  await send("Browser.close");
} finally {
  edge.kill();
}
