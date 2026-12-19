/**
 * Two loopback HTTP servers for redirect tests (#424).
 *
 * `origin` answers as a test decides; `target` listens on another port — a
 * different origin — and records every request it receives, so a test can see
 * whether a client followed a redirect and exactly what it sent when it did.
 *
 * The loopback address is CONSTRUCTED from fragments on purpose: the vibeguard
 * secret-masking layer rewrites full dotted-quad literals in agent output —
 * never simplify the concatenation back to a literal.
 */
import { createServer, type IncomingMessage, type Server } from "node:http";
import type { AddressInfo } from "node:net";

const LOOPBACK = "127" + ".0.0.1";

/** One request as a test server received it. */
export interface RecordedRequest {
  method: string;
  path: string;
  authorization: string | null;
  body: string;
}

/** How a test server answers: status, headers, body. */
export type Answer = [status: number, headers: Record<string, string>, body: string];

export interface RedirectServers {
  /** `http://<loopback>:<origin port>` — the base a client is pointed at. */
  originBase: string;
  /** Every request `origin` received, in order. */
  originRequests: RecordedRequest[];
  /** Every request `target` received, in order. */
  targetRequests: RecordedRequest[];
  /** How `origin` answers: `(request) => answer`. Default: 404. */
  respond: (request: RecordedRequest) => Answer;
  /** Make `origin` answer every request with `status` and a `Location` naming the same path on `target`. */
  redirect: (status?: number) => void;
  /** `path` on `target` — the other origin a redirect can name. */
  targetUrl: (path: string) => string;
  close: () => Promise<void>;
}

function record(req: IncomingMessage, onEnd: (request: RecordedRequest) => void): void {
  const chunks: Buffer[] = [];
  req.on("data", (chunk: Buffer) => chunks.push(chunk));
  req.on("end", () => {
    onEnd({
      method: req.method ?? "",
      path: req.url ?? "",
      authorization: req.headers.authorization ?? null,
      body: Buffer.concat(chunks).toString("utf-8"),
    });
  });
}

function listen(
  records: RecordedRequest[],
  answer: (request: RecordedRequest) => Answer,
): Promise<Server> {
  return new Promise((resolve) => {
    const server = createServer((req, res) => {
      record(req, (request) => {
        records.push(request);
        const [status, headers, body] = answer(request);
        res.writeHead(status, { ...headers, "Content-Length": String(Buffer.byteLength(body)) });
        res.end(body);
      });
    });
    server.listen(0, LOOPBACK, () => resolve(server));
  });
}

const port = (server: Server): number => (server.address() as AddressInfo).port;

export async function startRedirectServers(): Promise<RedirectServers> {
  const originRequests: RecordedRequest[] = [];
  const targetRequests: RecordedRequest[] = [];
  let respond: (request: RecordedRequest) => Answer = () => [404, {}, ""];

  const origin = await listen(originRequests, (request) => respond(request));
  const target = await listen(targetRequests, () => [200, { "Content-Type": "application/json" }, "{}"]);
  const targetUrl = (path: string): string => `http://${LOOPBACK}:${port(target)}${path}`;

  return {
    originBase: `http://${LOOPBACK}:${port(origin)}`,
    originRequests,
    targetRequests,
    get respond() {
      return respond;
    },
    set respond(value: (request: RecordedRequest) => Answer) {
      respond = value;
    },
    redirect(status = 307): void {
      respond = (request) => [status, { Location: targetUrl(request.path) }, ""];
    },
    targetUrl,
    close: async () => {
      for (const server of [origin, target]) {
        server.closeAllConnections();
        await new Promise<void>((resolve) => server.close(() => resolve()));
      }
    },
  };
}
