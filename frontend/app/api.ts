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
  const response = await fetch(`/api/v1${path}`, {
    method: method ?? (body ? "POST" : "GET"),
    body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
    headers,
    signal,
    cache: "no-store",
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
