import { createServer } from "node:http";
import { createHash, randomBytes } from "node:crypto";
import { spawn } from "node:child_process";
import { issuer, storeGrant, grant, clearGrant, cliHeaders } from "./access.js";
import { production, record, send, MelitraError } from "./http.js";
export async function login() {
  const state = randomBytes(32).toString("base64url");
  const verifier = randomBytes(48).toString("base64url");
  const server = createServer();
  let timer: NodeJS.Timeout | undefined;
  try {
    await new Promise<void>((ok, fail) =>
      server.once("error", fail).listen(0, "127.0.0.1", ok),
    );
    const address = server.address();
    if (!address || typeof address === "string")
      throw new Error("Loopback listener unavailable.");
    const host = "127.0.0.1:" + address.port;
    const redirect = "http://" + host + "/callback";
    const reg = record(
      (
        await send(
          issuer + "/register",
          "POST",
          cliHeaders(),
          { redirect_uris: [redirect], token_endpoint_auth_method: "none" },
        )
      ).data,
    );
    if (
      typeof reg.client_id !== "string" ||
      !/^melitra-desktop-[a-f0-9]{64}$/.test(reg.client_id)
    )
      throw new MelitraError("Invalid client registration.");
    const common = {
      client_id: reg.client_id,
      redirect_uri: redirect,
      resource: production + "/v1/mcp",
      scope: "builder.author",
    };
    const url =
      issuer +
      "/authorize?" +
      new URLSearchParams({
        ...common,
        response_type: "code",
        state,
        code_challenge: createHash("sha256")
          .update(verifier)
          .digest("base64url"),
        code_challenge_method: "S256",
      });
    const code = await new Promise<string>((ok, fail) => {
      timer = setTimeout(() => fail(new Error("Sign-in expired.")), 300000);
      server.on("request", (req, res) => {
        let callback: URL;
        try {
          callback = new URL(req.url ?? "/", "http://" + host);
        } catch {
          res.writeHead(400).end();
          return;
        }
        const q = callback.searchParams;
        const valid =
          req.method === "GET" &&
          req.headers.host === host &&
          callback.origin === "http://" + host &&
          callback.pathname === "/callback" &&
          q.getAll("state").length === 1 &&
          q.get("state") === state &&
          q.getAll("iss").length === 1 &&
          q.get("iss") === issuer;
        res.writeHead(valid ? 200 : 400, {
          "Content-Type": "text/plain",
          "Cache-Control": "no-store",
          "Referrer-Policy": "no-referrer",
          "Content-Security-Policy": "default-src 'none'",
        });
        res.end(
          valid
            ? "Return to the Melitra CLI to finish sign-in."
            : "Invalid sign-in callback.",
        );
        if (valid) {
          if (q.has("error") || q.getAll("code").length !== 1 || !q.get("code"))
            fail(new Error("Sign-in declined."));
          else ok(q.get("code")!);
        }
      });
      process.stderr.write(
        "Open this link on this computer to sign in:\n" + url + "\n",
      );
      const browser = spawn(
        process.platform === "darwin" ? "open" : "xdg-open",
        [url],
        { stdio: "ignore", detached: true },
      );
      browser.on("error", () => {});
      browser.unref();
    });
    const data = record(
      (
        await send(
          issuer + "/token",
          "POST",
          cliHeaders(),
          new URLSearchParams({
            ...common,
            grant_type: "authorization_code",
            code,
            code_verifier: verifier,
          }),
        )
      ).data,
    );
    if (
      typeof data.access_token !== "string" ||
      (data.scope ?? "builder.author") !== "builder.author"
    )
      throw new MelitraError("Builder access was not granted.");
    storeGrant(data.access_token, reg.client_id);
  } finally {
    clearTimeout(timer);
    server.close();
    server.closeAllConnections();
  }
}
export async function logout() {
  const auth = grant();
  if (!auth) return;
  clearGrant();
  try {
    await send(
      issuer + "/revoke",
      "POST",
      cliHeaders(),
      new URLSearchParams({ client_id: auth.clientId, token: auth.token }),
      10000,
    );
  } catch {
    throw new Error("Signed out locally. Server revocation is unconfirmed.");
  }
}
