const http = require("http");
const path = require("path");
const crypto = require("crypto");
const express = require("express");
const { Server } = require("socket.io");

const ALLOWED_EVENTS = new Set(["notification", "tournament_update"]);
const ROOM_PATTERN = /^(user|tournament|match):\d+$/;
const MAX_PUBLIC_MESSAGE = 200;
const HISTORY_LIMIT = 50;
const RATE_LIMIT = 5;
const RATE_WINDOW_MS = 10000;

function safeEqual(a, b) {
  const x = Buffer.from(String(a || ""));
  const y = Buffer.from(String(b || ""));
  return x.length === y.length && crypto.timingSafeEqual(x, y);
}

function createRealtimeServer(options = {}) {
  const {
    apiBaseUrl = "http://localhost:8000",
    internalKey = "",
    origins = ["http://localhost:3000"],
    pushIntervalMs = 5000,
    fetchImpl = fetch,
  } = options;

  const app = express();
  app.use(express.json({ limit: "10kb" }));
  app.use(express.static(path.join(__dirname, "..", "public")));

  const httpServer = http.createServer(app);
  const io = new Server(httpServer, { cors: { origin: origins } });

  const state = { guestSeq: 0, pushSeq: 0, history: [], timer: null, startedAt: Date.now() };
  const now = () => new Date().toISOString();
  const onlineCount = () => io.of("/").sockets.size;
  const reply = (ack, body) => { if (typeof ack === "function") ack(body); };
  const validId = (value) => { const n = Number(value); return Number.isInteger(n) && n > 0 ? n : null; };

  // ---------- helper ke FastAPI ----------
  function callApi(pathname, token, init = {}) {
    return fetchImpl(`${apiBaseUrl}${pathname}`, {
      ...init,
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      signal: AbortSignal.timeout(5000),
    });
  }

  async function errorMessage(res) {
    try {
      const data = await res.json();
      return (data && data.error && data.error.message) || "Permintaan ditolak";
    } catch {
      return "Permintaan ditolak";
    }
  }

  function broadcastOnline() {
    io.emit("online_count", { count: onlineCount(), timestamp: now() });
  }

  // ---------- HTTP ----------
  app.get("/health", (_req, res) => res.json({ status: "ok", online: onlineCount() }));

  // Hanya FastAPI yang boleh memanggil ini (dijaga X-Internal-Key)
  app.post("/internal/events", (req, res) => {
    if (!internalKey) return res.status(503).json({ error: "internal endpoint disabled" });
    if (!safeEqual(req.get("X-Internal-Key"), internalKey)) {
      return res.status(401).json({ error: "unauthorized" });
    }
    const { event, payload, rooms = [] } = req.body || {};
    if (!ALLOWED_EVENTS.has(event)) return res.status(400).json({ error: "event not allowed" });
    if (!Array.isArray(rooms) || !rooms.every((r) => typeof r === "string" && ROOM_PATTERN.test(r))) {
      return res.status(400).json({ error: "invalid rooms" });
    }
    const target = rooms.reduce((op, room) => op.to(room), io);
    target.emit(event, payload ?? {});
    return res.json({ ok: true });
  });

  // ---------- autentikasi socket (opsional: tamu boleh) ----------
  io.use(async (socket, next) => {
    const token = socket.handshake.auth && socket.handshake.auth.token;
    if (!token) {
      socket.data.user = null;
      return next();
    }
    try {
      const res = await callApi("/api/auth/me", token);
      if (!res.ok) return next(new Error("unauthorized"));
      socket.data.user = await res.json();
      socket.data.token = token;
      return next();
    } catch {
      return next(new Error("auth_service_unavailable"));
    }
  });

  io.on("connection", (socket) => {
    const user = socket.data.user;
    socket.data.name = user ? user.username : `Pengguna-${++state.guestSeq}`;
    socket.data.recent = [];
    if (user) socket.join(`user:${user.id}`);

    socket.emit("init", {
      name: socket.data.name,
      authenticated: Boolean(user),
      online: onlineCount(),
      messages: state.history,
      timestamp: now(),
    });
    broadcastOnline();

    // pesan publik dengan timestamp
    socket.on("public_message", (content, ack) => {
      if (typeof content !== "string") return reply(ack, { ok: false, error: "Pesan tidak valid" });
      const text = content.trim();
      if (!text || text.length > MAX_PUBLIC_MESSAGE) {
        return reply(ack, { ok: false, error: `Pesan harus 1-${MAX_PUBLIC_MESSAGE} karakter` });
      }
      const t = Date.now();
      socket.data.recent = socket.data.recent.filter((x) => t - x < RATE_WINDOW_MS);
      if (socket.data.recent.length >= RATE_LIMIT) {
        return reply(ack, { ok: false, error: "Terlalu cepat, tunggu beberapa detik" });
      }
      socket.data.recent.push(t);

      const message = { timestamp: now(), user: socket.data.name, content: text };
      state.history.push(message);
      if (state.history.length > HISTORY_LIMIT) state.history.shift();
      io.emit("public_message", message);
      return reply(ack, { ok: true });
    });

    // pantau turnamen (publik)
    socket.on("join_tournament", (id, ack) => {
      const n = validId(id);
      if (!n) return reply(ack, { ok: false, error: "ID turnamen tidak valid" });
      socket.join(`tournament:${n}`);
      return reply(ack, { ok: true });
    });
    socket.on("leave_tournament", (id) => {
      const n = validId(id);
      if (n) socket.leave(`tournament:${n}`);
    });

    // chat match room: hak akses diputuskan FastAPI
    socket.on("join_match", async (id, ack) => {
      const n = validId(id);
      if (!socket.data.user || !n) {
        return reply(ack, { ok: false, error: "Login diperlukan dan ID match harus valid" });
      }
      try {
        const res = await callApi(`/api/matches/${n}/chat?limit=50`, socket.data.token);
        if (!res.ok) return reply(ack, { ok: false, status: res.status, error: await errorMessage(res) });
        socket.join(`match:${n}`);
        return reply(ack, { ok: true, history: await res.json() });
      } catch {
        return reply(ack, { ok: false, error: "Layanan API tidak tersedia" });
      }
    });
    socket.on("leave_match", (id) => {
      const n = validId(id);
      if (n) socket.leave(`match:${n}`);
    });

    socket.on("chat_send", async (data, ack) => {
      const n = validId(data && data.matchId);
      if (!socket.data.user || !n || !socket.rooms.has(`match:${n}`)) {
        return reply(ack, { ok: false, error: "Masuk ke match room terlebih dahulu" });
      }
      try {
        const res = await callApi(`/api/matches/${n}/chat`, socket.data.token, {
          method: "POST",
          body: JSON.stringify({ content: data.content }),
        });
        if (!res.ok) return reply(ack, { ok: false, status: res.status, error: await errorMessage(res) });
        io.to(`match:${n}`).emit("chat_message", await res.json());
        return reply(ack, { ok: true });
      } catch {
        return reply(ack, { ok: false, error: "Layanan API tidak tersedia" });
      }
    });

    socket.on("disconnect", () => broadcastOnline());
  });

  // ---------- server push berkala (setInterval) ----------
  const rand = (min, max) => Math.floor(Math.random() * (max - min + 1)) + min;
  function pushTick() {
    state.pushSeq += 1;
    io.emit("server_push", {
      timestamp: now(),
      sequence: state.pushSeq,
      simulated: true,
      data: {
        online: onlineCount(),
        live_matches: rand(2, 9),
        registrations_today: rand(10, 60),
        uptime_seconds: Math.round((Date.now() - state.startedAt) / 1000),
      },
    });
  }

  function start(port = 4000) {
    return new Promise((resolve) => {
      state.timer = setInterval(pushTick, pushIntervalMs);
      httpServer.listen(port, () => resolve(httpServer.address().port));
    });
  }

  function stop() {
    clearInterval(state.timer);
    return new Promise((resolve) => io.close(() => resolve()));
  }

  return { app, io, httpServer, start, stop, pushTick };
}

module.exports = { createRealtimeServer };