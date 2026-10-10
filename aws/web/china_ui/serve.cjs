const http = require("node:http");
const fs = require("node:fs");
const path = require("node:path");

const root = __dirname;
const port = Number(process.env.CONTROL_PANEL_PORT || 4176);
const types = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".svg": "image/svg+xml",
  ".glb": "model/gltf-binary",
  ".mp4": "video/mp4",
};

const server = http.createServer((request, response) => {
  let requestPath;
  try { requestPath = decodeURIComponent((request.url || "/").split("?")[0]); }
  catch { response.writeHead(400); response.end("Bad request"); return; }
  const relative = requestPath === "/" ? "/index.html" : requestPath;
  const filePath = path.resolve(root, `.${relative}`);
  if (filePath !== root && !filePath.startsWith(root + path.sep)) {
    response.writeHead(403); response.end("Forbidden"); return;
  }
  fs.stat(filePath, (error, stat) => {
    if (error || !stat.isFile()) {
      response.writeHead(404); response.end("Not found"); return;
    }
    const headers = { "Content-Type": types[path.extname(filePath).toLowerCase()] || "application/octet-stream", "Cache-Control": "no-store", "Accept-Ranges": "bytes" };
    let start = 0, end = stat.size - 1, status = 200;
    if (request.headers.range) {
      const match = /^bytes=(\d*)-(\d*)$/.exec(request.headers.range);
      if (!match || (!match[1] && !match[2])) {
        response.writeHead(416, { ...headers, "Content-Range": `bytes */${stat.size}` }); response.end(); return;
      }
      if (!match[1]) start = Math.max(0, stat.size - Number(match[2]));
      else {
        start = Number(match[1]);
        end = match[2] ? Math.min(Number(match[2]), end) : end;
      }
      if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start > end || start >= stat.size) {
        response.writeHead(416, { ...headers, "Content-Range": `bytes */${stat.size}` }); response.end(); return;
      }
      headers["Content-Range"] = `bytes ${start}-${end}/${stat.size}`;
      status = 206;
    }
    headers["Content-Length"] = Math.max(0, end - start + 1);
    response.writeHead(status, headers);
    if (request.method === "HEAD" || stat.size === 0) { response.end(); return; }
    const stream = fs.createReadStream(filePath, { start, end });
    stream.on("error", () => response.destroy());
    response.on("close", () => stream.destroy());
    stream.pipe(response);
  });
});

server.listen(port, "127.0.0.1", () => {
  console.log(`COURTSIDE control panel: http://127.0.0.1:${port}/`);
});
