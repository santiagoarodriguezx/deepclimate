import { createHash, timingSafeEqual } from "node:crypto";

const MAX_BODY_BYTES = 8192;
const attempts: number[] = [];

function matches(value: string, expected: string): boolean {
  const digest = (input: string) => createHash("sha256").update(input).digest();
  return timingSafeEqual(digest(value), digest(expected));
}

export async function POST(request: Request): Promise<Response> {
  const internalKey = process.env.DEEPCLIMATE_INTERNAL_API_KEY?.trim();
  const username = process.env.DEEPCLIMATE_AGENT_USERNAME;
  const password = process.env.DEEPCLIMATE_AGENT_PASSWORD;
  const allowedOrigin = process.env.DEEPCLIMATE_PUBLIC_ORIGIN;
  if (!internalKey || !username || !password || !allowedOrigin) {
    return Response.json({ detail: "El acceso al agente no está configurado." }, { status: 503 });
  }

  const site = request.headers.get("sec-fetch-site");
  if (request.headers.get("origin") !== allowedOrigin || (site && site !== "same-origin")) {
    return Response.json({ detail: "Origen no autorizado." }, { status: 403 });
  }

  const now = Date.now();
  while (attempts.length && now - attempts[0] >= 60_000) attempts.shift();
  if (attempts.length >= 30) {
    return Response.json({ detail: "Límite de solicitudes alcanzado." }, { status: 429, headers: { "Retry-After": "60" } });
  }
  attempts.push(now);

  const authorization = request.headers.get("authorization") ?? "";
  const expected = `Basic ${Buffer.from(`${username}:${password}`, "utf8").toString("base64")}`;
  if (!matches(authorization, expected)) {
    return Response.json({ detail: "Autenticación requerida." }, {
      status: 401,
      headers: { "WWW-Authenticate": 'Basic realm="DeepClimate Jev", charset="UTF-8"', "Cache-Control": "no-store" },
    });
  }

  if (!request.headers.get("content-type")?.toLowerCase().startsWith("application/json")) {
    return Response.json({ detail: "Se requiere JSON." }, { status: 415 });
  }
  if (Number(request.headers.get("content-length")) > MAX_BODY_BYTES) {
    return Response.json({ detail: "Solicitud demasiado grande." }, { status: 413 });
  }
  const reader = request.body?.getReader();
  if (!reader) return Response.json({ detail: "Solicitud vacía." }, { status: 400 });
  const chunks: Uint8Array[] = [];
  let size = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > MAX_BODY_BYTES) {
      await reader.cancel();
      return Response.json({ detail: "Solicitud demasiado grande." }, { status: 413 });
    }
    chunks.push(value);
  }

  const backend = (process.env.SIATA_BACKEND_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
  try {
    const response = await fetch(`${backend}/api/agent/query`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Internal-API-Key": internalKey },
      body: Buffer.concat(chunks),
      cache: "no-store",
      signal: AbortSignal.timeout(35000),
    });
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store", "Cross-Origin-Resource-Policy": "same-origin" },
    });
  } catch {
    return Response.json({ detail: "El servicio del agente no está disponible." }, { status: 503 });
  }
}
