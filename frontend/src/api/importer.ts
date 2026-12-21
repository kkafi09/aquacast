export type OperatorSession = {
  enabled: boolean;
  authenticated: boolean;
  operator_name?: string;
  csrf_token?: string;
  expires_at?: string;
};

export type CatalogItem = {
  archive_id: string;
  year: number;
  filename: string;
  size_bytes: number | null;
  md5: string | null;
  available_local: boolean;
  status: "active" | "processing" | "available" | "missing";
  provisional: boolean;
};

export type ImportEvent = {
  id: number;
  stage: string;
  state: string;
  attempt: number;
  completed_steps: number | null;
  total_steps: number | null;
  message: string | null;
  detail: Record<string, unknown> | null;
  created_at: string | null;
};

export type ImportJob = {
  job_id: string;
  year: number;
  source_kind: string;
  archive_name: string;
  sha256: string;
  md5: string | null;
  size_bytes: number;
  operator_name: string;
  stage: string;
  state: string;
  attempt: number;
  max_attempts: number;
  dag_run_id: string | null;
  ml_dag_run_id: string | null;
  source_gold_version: number | null;
  output_gold_version: number | null;
  output_ml_version: number | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string | null;
  started_at: string | null;
  updated_at: string | null;
  finished_at: string | null;
  events?: ImportEvent[];
};

export class ImportApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function parseError(res: Response): Promise<ImportApiError> {
  try {
    const body = (await res.json()) as {
      detail?: { code?: string; message?: string } | string;
    };
    if (typeof body.detail === "string") {
      return new ImportApiError(res.status, "http_error", body.detail);
    }
    if (body.detail?.message) {
      return new ImportApiError(res.status, body.detail.code ?? "http_error", body.detail.message);
    }
  } catch {
    /* non-json body */
  }
  return new ImportApiError(res.status, "http_error", `Permintaan impor gagal (${res.status}).`);
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { credentials: "same-origin", ...init });
  } catch {
    throw new ImportApiError(0, "unavailable", "Layanan impor lokal tidak aktif.");
  }
  if (!res.ok) throw await parseError(res);
  return (await res.json()) as T;
}

export const importerApi = {
  me: () => req<OperatorSession>("/imports/auth/me"),
  login: (username: string, password: string) =>
    req<OperatorSession>("/imports/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    }),
  logout: () => req<{ authenticated: boolean }>("/imports/auth/logout", { method: "POST" }),
  catalog: () => req<{ items: CatalogItem[] }>("/imports/catalog"),
  jobs: () => req<{ items: ImportJob[] }>("/imports/jobs"),
  job: (id: string) => req<ImportJob>(`/imports/jobs/${encodeURIComponent(id)}`),
  createFromCatalog: (archive_id: string, csrf: string) =>
    req<ImportJob | { status: "already_available"; year: number; message: string }>(
      "/imports/jobs",
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrf,
          "Idempotency-Key": `cat-${archive_id}-${Date.now()}`,
        },
        body: JSON.stringify({ archive_id }),
      },
    ),
  retry: (id: string, csrf: string) =>
    req<ImportJob>(`/imports/jobs/${encodeURIComponent(id)}/retry`, {
      method: "POST",
      headers: { "X-CSRF-Token": csrf },
    }),
  retryMl: (id: string, csrf: string) =>
    req<{ status: string; ml_dag_run_id: string; gold_version: number }>(
      `/imports/jobs/${encodeURIComponent(id)}/retry-ml`,
      {
        method: "POST",
        headers: { "X-CSRF-Token": csrf },
      },
    ),
  uploadZip: (
    file: File,
    year: number | undefined,
    csrf: string,
    onProgress: (loaded: number, total: number) => void,
  ): Promise<ImportJob | { status: "already_available"; year: number; message: string }> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/imports/jobs");
      xhr.withCredentials = true;
      xhr.setRequestHeader("X-CSRF-Token", csrf);
      xhr.setRequestHeader("Idempotency-Key", `up-${file.name}-${file.size}-${file.lastModified}`);
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) onProgress(e.loaded, e.total);
      };
      xhr.onerror = () =>
        reject(new ImportApiError(0, "network", "Koneksi terputus saat mengunggah arsip."));
      xhr.onload = () => {
        try {
          const data = JSON.parse(xhr.responseText || "{}");
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve(data);
          } else {
            const msg = data?.detail?.message || `Unggahan ditolak (${xhr.status}).`;
            reject(new ImportApiError(xhr.status, data?.detail?.code || "upload_failed", msg));
          }
        } catch {
          reject(new ImportApiError(xhr.status, "upload_failed", `Unggahan gagal (${xhr.status}).`));
        }
      };
      const form = new FormData();
      form.append("file", file);
      if (year) form.append("year", String(year));
      xhr.send(form);
    }),
};
