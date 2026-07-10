import { Router } from "express";

const startedAt = Date.now();
let requestCount = 0;

export function bumpRequestCount() {
  requestCount += 1;
}

export const metricsRouter = Router();

metricsRouter.get("/", (_req, res) => {
  const uptime = (Date.now() - startedAt) / 1000;
  const body = [
    "# HELP meet_up 1 if process is up",
    "# TYPE meet_up gauge",
    "meet_up 1",
    "# HELP meet_process_uptime_seconds Process uptime",
    "# TYPE meet_process_uptime_seconds gauge",
    `meet_process_uptime_seconds ${uptime.toFixed(3)}`,
    "# HELP meet_http_requests_total Approximate request counter",
    "# TYPE meet_http_requests_total counter",
    `meet_http_requests_total ${requestCount}`,
    "",
  ].join("\n");

  res.set("Content-Type", "text/plain; version=0.0.4");
  res.send(body);
});
