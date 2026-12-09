/**
 * QuantumVista Local Web Studio Server (零依赖 Node.js 高性能静态与健康检查服务器)
 * 用法: node server.mjs [端口号, 默认 8765]
 */

import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_ROOT = path.join(__dirname, "web");
const PORT = Number(process.env.PORT || process.argv[2] || 8765);

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".ico": "image/x-icon",
};

const server = http.createServer((req, res) => {
  const urlObj = new URL(req.url || "/", `http://${req.headers.host || "localhost"}`);
  if (urlObj.pathname === "/api/health") {
    res.writeHead(200, { "Content-Type": "application/json; charset=utf-8" });
    res.end(JSON.stringify({ status: "ok", app: "QuantumVista", version: "1.0.0" }));
    return;
  }

  const relPath = urlObj.pathname === "/" ? "index.html" : urlObj.pathname.replace(/^\/+/, "");
  const safePath = path.normalize(path.join(WEB_ROOT, relPath));
  if (!safePath.startsWith(WEB_ROOT)) {
    res.writeHead(403);
    res.end("Forbidden");
    return;
  }

  fs.readFile(safePath, (err, content) => {
    if (err) {
      res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
      res.end("404 Not Found");
      return;
    }
    const ext = path.extname(safePath).toLowerCase();
    res.writeHead(200, {
      "Content-Type": MIME_TYPES[ext] || "application/octet-stream",
      "Cache-Control": "no-cache",
    });
    res.end(content);
  });
});

server.listen(PORT, "127.0.0.1", () => {
  console.log("================================================================");
  console.log("  QuantumVista (量子视界) 可视化交互实验室已启动！");
  console.log(`  请在浏览器打开: http://127.0.0.1:${PORT}`);
  console.log("  按 Ctrl + C 可停止服务。");
  console.log("================================================================");
});
