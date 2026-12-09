import type { paths } from "./schema";

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

type Get<P extends keyof paths> = paths[P] extends {
  get: { responses: { 200: { content: { "application/json": infer R } } } };
}
  ? R
  : never;

type Query<P extends keyof paths> = paths[P] extends {
  get: { parameters: { query?: infer Q } };
}
  ? Q
  : never;

export type Path = keyof paths;
export type Res<P extends Path> = Get<P>;
export type Params<P extends Path> = NonNullable<Query<P>>;

const BASE = import.meta.env.VITE_API_BASE ?? "";

export async function apiGet<P extends Path>(
  path: P,
  query?: Params<P>,
  signal?: AbortSignal,
): Promise<Res<P>> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(query ?? {})) {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  }
  const url = `${BASE}${path}${qs.size ? `?${qs}` : ""}`;
  let res: Response;
  try {
    res = await fetch(url, { signal, headers: { Accept: "application/json" } });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "network", "Tidak dapat menghubungi server API.");
  }
  if (!res.ok) {
    let code = "http_error";
    let message = `Permintaan gagal (${res.status}).`;
    try {
      const body = (await res.json()) as { error?: { code: string; message: string } };
      if (body.error) {
        code = body.error.code;
        message = body.error.message;
      }
    } catch {
      /* body is not json */
    }
    throw new ApiError(res.status, code, message);
  }
  return (await res.json()) as Res<P>;
}
