// Starts Vereinsheim for the browser tests: the backend (uvicorn) serves the built web app (frontend/dist) on a free
// port, in development mode, with a throwaway data folder and a first administrator. The address goes to the tests
// in E2E_URL (workers inherit the environment set here).
import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

export const ADMIN = { login: "anna", password: "correct horse battery" };

function freePort(): Promise<number> {
  return new Promise((done, fail) => {
    const probe = createServer();
    probe.once("error", fail);
    probe.listen(0, "127.0.0.1", () => {
      const address = probe.address();
      probe.close(() => (typeof address === "object" && address ? done(address.port) : fail(new Error("no port"))));
    });
  });
}

export default async function globalSetup(): Promise<() => Promise<void>> {
  const frontend = resolve(import.meta.dirname, "..");
  const dist = join(frontend, "dist");
  if (!existsSync(join(dist, "index.html"))) throw new Error("frontend/dist is missing: run `npm run build` first");
  const port = await freePort();
  const data = mkdtempSync(join(tmpdir(), "vh-e2e-"));
  const vpn = join(data, "vpn"); // the volumes shared with the VPN's container, which vpn.spec.ts plays
  for (const name of ["config", "state"]) mkdirSync(join(vpn, name), { recursive: true });
  process.env.E2E_VPN_DIR = vpn;
  const server = spawn(
    "uv",
    ["run", "--frozen", "uvicorn", "app.main:create_app", "--factory", "--host", "127.0.0.1", "--port", String(port)],
    {
      cwd: resolve(frontend, "..", "backend"),
      env: {
        ...process.env,
        VH_DEV: "1",
        VH_DATA_DIR: join(data, "data"),
        VH_DATA_KEY: randomBytes(32).toString("base64").replace(/\+/g, "-").replace(/\//g, "_"), // Fernet: padded
        VH_ADMIN_LOGIN: ADMIN.login,
        VH_ADMIN_PASSWORD: ADMIN.password,
        VH_WEB_DIR: dist,
        VH_MAIL_WORKER: "0",
        VH_VPN_DIR: vpn,
        VH_VPN_ENDPOINT: "verein.example.org:51820",
        VH_ADMIN_URL: "https://verein.example.org:8443/admin",
        VH_PUBLIC_URL: "http://127.0.0.1", // links in e-mails need it; no port, as the app makes the address by itself
      },
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
  let log = "";
  const stop = async (): Promise<void> => {
    if (server.exitCode === null && server.signalCode === null) {
      server.kill("SIGTERM");
      await new Promise((done) => server.once("exit", done));
    }
    rmSync(data, { recursive: true, force: true });
  };
  const started = new Promise<string>((done, fail) => {
    const timer = setTimeout(() => fail(new Error(`the server did not start:\n${log}`)), 60_000);
    const read = (chunk: Buffer): void => {
      log += chunk.toString();
      if (log.includes("Application startup complete")) {
        clearTimeout(timer);
        done(`http://127.0.0.1:${port}`);
      }
    };
    server.stdout.on("data", read);
    server.stderr.on("data", read);
    server.on("exit", (code) => fail(new Error(`the server stopped (${code}):\n${log}`)));
  });
  let url: string;
  try {
    url = await started;
  } catch (err) {
    await stop(); // no server or data folder left behind when the start fails
    throw err;
  }
  process.env.E2E_URL = url;
  return stop;
}
