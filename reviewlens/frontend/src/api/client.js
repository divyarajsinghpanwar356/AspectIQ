import axios from "axios";

// Uses VITE_API_BASE_URL when set, otherwise relative /api (proxied by Vite in dev).
const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

const api = axios.create({
  baseURL: API_BASE,
  timeout: 60000,
});

export function getApiErrorMessage(err) {
  return (
    err?.response?.data?.detail ||
    err?.message ||
    "Something went wrong while contacting the server."
  );
}

export async function fetchHealth() {
  const { data } = await api.get("/health");
  return data;
}

export async function fetchProducts() {
  const { data } = await api.get("/products");
  return data;
}

export async function createProduct(payload) {
  const { data } = await api.post("/products", payload);
  return data;
}

export async function uploadReviewsCsv(productId, file) {
  const formData = new FormData();
  formData.append("file", file);
  const { data } = await api.post(`/products/${productId}/reviews/upload`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function startAnalysis(productId, reprocess = false) {
  const { data } = await api.post(`/products/${productId}/analyze`, null, {
    params: { reprocess },
  });
  return data;
}

export async function fetchAnalysisStatus(productId) {
  const { data } = await api.get(`/products/${productId}/analysis/status`);
  return data;
}

export async function fetchProductInsights(productId) {
  const { data } = await api.get(`/products/${productId}/insights`);
  return data;
}

export async function fetchAspectDrilldown(productId, aspect) {
  const { data } = await api.get(
    `/products/${productId}/aspects/${encodeURIComponent(aspect)}/reviews`
  );
  return data;
}

export async function fetchComparison(productIds) {
  const { data } = await api.get("/compare", {
    params: { product_ids: productIds.join(",") },
  });
  return data;
}

export async function runEvaluation() {
  const { data } = await api.post("/evaluation/run");
  return data;
}

export async function fetchEvaluationReport() {
  const { data } = await api.get("/evaluation/report");
  return data;
}

// ── Image Analysis ──────────────────────────────────────────────────────────
// Uploads a product image to the backend; the AI vision layer analyzes it and
// returns a generated review with per-aspect sentiments.
export async function analyzeProductImageApi(productId, imageFile) {
  const formData = new FormData();
  formData.append("file", imageFile);
  const { data } = await api.post(
    `/products/${productId}/image-review`,
    formData,
    {
      headers: { "Content-Type": "multipart/form-data" },
      // Allow up to 2 minutes for vision inference
      timeout: 120000,
    }
  );
  return data;
}
