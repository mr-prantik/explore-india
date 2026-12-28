import * as SecureStore from "expo-secure-store";

const API_BASE_URL = "https://5544-103-51-150-69.ngrok-free.app";

export async function apiRequest<T>(
  endpoint: string,
  options: RequestInit = {},
): Promise<T> {
  const token = await SecureStore.getItemAsync("explore_india_access_token");

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(
      data.detail || `Request failed with status ${response.status}`,
    );
  }

  return data as T;
}
