import { apiRequest } from "./api";

interface HealthResponse {
  status: string;
  database: string;
}

export async function testApiConnection() {
  try {
    const result = await apiRequest<HealthResponse>("/health");

    console.log("API connection successful:", result);

    return result;
  } catch (error) {
    console.error("API connection failed:", error);
    throw error;
  }
}
