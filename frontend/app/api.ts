export type Profile = { full_name: string; role: string };
export type Report = {
  id: string;
  title: string;
  description: string;
  category: string;
  latitude: number;
  longitude: number;
  status: string;
  created_at: string;
  has_photo: boolean;
  has_resolution_photo: boolean;
  priority: string | null;
  has_video: boolean;
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function request<T>(
  path: string,
  { token, body, signal, method }: { token?: string; body?: object; signal?: AbortSignal; method?: "PATCH" } = {},
): Promise<T> {
  const headers = new Headers({ Accept: "application/json" });
  if (body && !(body instanceof FormData)) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const timeout = AbortSignal.timeout(30_000);
  const requestSignal = signal ? AbortSignal.any([signal, timeout]) : timeout;
  const response = await fetch(`/api/v1${path}`, {
    method: method ?? (body ? "POST" : "GET"),
    body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
    headers,
    signal: requestSignal,
    cache: "no-store",
  }).catch((failure) => {
    if (timeout.aborted && !signal?.aborted) {
      throw new ApiError(504, "The report service took too long to respond. Please try again.");
    }
    throw failure;
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    const message = typeof error?.detail === "string" ? error.detail : "Please check your details and try again.";
    throw new ApiError(response.status, response.status >= 500 ? "The report service is unavailable. Try again shortly." : message);
  }
  return response.json();
}

export function errorMessage(error: unknown) {
  return error instanceof ApiError ? error.message : "Could not reach the report service. Try again.";
}
