// The stand-in API over HTTP, for UI work without the backend. All the logic is in api.mjs, which the tests also use.
// In the chat, "fail" returns a 500, "next friday" offers two dates, and a full table offers other times.
import { createServer } from "node:http";
import { createApi } from "./api.mjs";

const port = Number(process.env.VAIU_API_PORT || 4000);
const delay = Number(process.env.VAIU_MOCK_DELAY ?? 300);
const api = createApi();

createServer((req, res) => {
  let raw = "";
  req.on("data", (c) => (raw += c));
  req.on("end", () => setTimeout(() => {
    let body = {};
    try { body = raw ? JSON.parse(raw) : {}; } catch { /* the handler answers 400-style errors itself */ }
    const { status, body: out } = api.handle(req.method, req.url, body);
    res.writeHead(status, { "Content-Type": "application/json" });
    res.end(JSON.stringify(out));
  }, delay));
}).listen(port, "127.0.0.1", () => console.log(`mock API on ${port}`));
