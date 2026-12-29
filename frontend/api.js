import axios from "axios";

export const api = axios.create({
  baseURL: "http://127.0.0.1:8765",
  timeout: 300000,
});

export function explain(error) {
  const detail = error.response?.data?.detail;
  if (Array.isArray(detail)) return detail.map((e) => e.msg).join(" · ");
  if (typeof detail === "string") return detail;
  if (error.code === "ERR_NETWORK")
    return "Cannot reach FastAPI. Start the backend on port 8765 and retry.";
  if (error.code === "ECONNABORTED")
    return "Request timed out. Refresh the chat before retrying.";
  return error.message || "Request failed.";
}
