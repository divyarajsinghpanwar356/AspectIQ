/**
 * UploadProcessPage.jsx
 * ─────────────────────
 * Two-tab page:
 *   Tab 1 – CSV Upload  : upload a reviews.csv → clean → run LLM extraction
 *   Tab 2 – Image Upload: upload a product photo → AI vision → aspect review
 *
 * Both tabs share the same product selector dropdown at the top.
 */

import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  CheckCircle2,
  FileSpreadsheet,
  ImageIcon,
  Play,
  RefreshCw,
  UploadCloud,
  X,
} from "lucide-react";
import {
  analyzeProductImageApi,
  fetchAnalysisStatus,
  fetchProducts,
  getApiErrorMessage,
  startAnalysis,
  uploadReviewsCsv,
} from "../api/client";
import { EmptyState } from "../components/Skeletons";
import { useToast } from "../components/ToastContext";

// ── Sentiment badge helper ──────────────────────────────────────────────────
function SentimentBadge({ sentiment }) {
  const s = (sentiment || "").toLowerCase();
  const styles =
    s === "positive"
      ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300"
      : s === "negative"
      ? "bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300"
      : "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300";
  return (
    <span
      className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${styles}`}
    >
      {sentiment || "Mixed"}
    </span>
  );
}

// ── Confidence bar helper ───────────────────────────────────────────────────
function ConfidenceBar({ value }) {
  const pct = Math.round((value || 0) * 100);
  const color =
    pct >= 70
      ? "bg-emerald-500"
      : pct >= 40
      ? "bg-amber-500"
      : "bg-rose-500";
  return (
    <div className="mt-1.5 flex items-center gap-2 text-xs text-slate-500">
      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="w-8 text-right font-mono">{pct}%</span>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════
export default function UploadProcessPage() {
  const { showToast } = useToast();
  const [searchParams] = useSearchParams();

  // Shared state
  const [products, setProducts] = useState([]);
  const [selectedProductId, setSelectedProductId] = useState("");
  // "csv" | "image"
  const [activeTab, setActiveTab] = useState("csv");

  // ── CSV tab state ─────────────────────────────────────────────────────────
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [cleaningReport, setCleaningReport] = useState(null);
  const [reprocess, setReprocess] = useState(false);
  const [analysisStatus, setAnalysisStatus] = useState(null);
  const [starting, setStarting] = useState(false);
  const pollRef = useRef(null);

  // ── Image tab state ───────────────────────────────────────────────────────
  const [imageFile, setImageFile] = useState(null);
  const [imagePreviewUrl, setImagePreviewUrl] = useState(null);
  const [analyzingImage, setAnalyzingImage] = useState(false);
  const [imageResult, setImageResult] = useState(null); // ImageAnalysisResponse from API
  const imageInputRef = useRef(null);

  // ── Load products on mount ────────────────────────────────────────────────
  useEffect(() => {
    fetchProducts()
      .then((list) => {
        setProducts(list);
        const paramId = searchParams.get("productId");
        if (paramId && list.some((p) => String(p.id) === paramId)) {
          setSelectedProductId(paramId);
        } else if (list.length > 0) {
          setSelectedProductId(String(list[0].id));
        }
      })
      .catch((err) => showToast(getApiErrorMessage(err), "error"));
  }, [searchParams, showToast]);

  // Load analysis status when product changes (CSV tab)
  useEffect(() => {
    if (!selectedProductId) return;
    fetchAnalysisStatus(selectedProductId)
      .then(setAnalysisStatus)
      .catch(() => {});
  }, [selectedProductId]);

  // Cleanup poll interval on unmount
  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  // ── CSV handlers ──────────────────────────────────────────────────────────
  async function handleUpload(e) {
    e.preventDefault();
    if (!selectedProductId) { showToast("Select a product first.", "error"); return; }
    if (!selectedFile) { showToast("Choose a CSV file containing a 'review_text' column.", "error"); return; }

    setUploading(true);
    try {
      const res = await uploadReviewsCsv(selectedProductId, selectedFile);
      setCleaningReport(res.cleaning_report);
      showToast(res.message, "success");
      const status = await fetchAnalysisStatus(selectedProductId);
      setAnalysisStatus(status);
    } catch (err) {
      showToast(getApiErrorMessage(err), "error");
    } finally {
      setUploading(false);
    }
  }

  async function handleRunAnalysis() {
    if (!selectedProductId) return;
    setStarting(true);
    try {
      await startAnalysis(selectedProductId, reprocess);
      showToast("Aspect-sentiment extraction started.", "info");

      if (pollRef.current) clearInterval(pollRef.current);
      const pollOnce = async () => {
        try {
          const st = await fetchAnalysisStatus(selectedProductId);
          setAnalysisStatus(st);
          if (st.status === "completed" || st.status === "idle") {
            clearInterval(pollRef.current);
            pollRef.current = null;
            if (st.status === "completed") showToast("Analysis completed!", "success");
          }
        } catch (err) {
          clearInterval(pollRef.current);
          pollRef.current = null;
          showToast(getApiErrorMessage(err), "error");
        }
      };

      await pollOnce();
      pollRef.current = setInterval(pollOnce, 800);
    } catch (err) {
      showToast(getApiErrorMessage(err), "error");
    } finally {
      setStarting(false);
    }
  }

  // ── Image handlers ────────────────────────────────────────────────────────
  function handleImageSelect(file) {
    if (!file) return;
    // Validate type
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      showToast("Only JPG, PNG, or WEBP images are accepted.", "error");
      return;
    }
    // Validate size (5 MB max)
    if (file.size > 5 * 1024 * 1024) {
      showToast("Image must be smaller than 5 MB.", "error");
      return;
    }
    setImageFile(file);
    setImagePreviewUrl(URL.createObjectURL(file));
    setImageResult(null); // clear previous result
  }

  function handleImageDrop(e) {
    e.preventDefault();
    const file = e.dataTransfer.files?.[0];
    handleImageSelect(file);
  }

  function clearImage() {
    setImageFile(null);
    if (imagePreviewUrl) URL.revokeObjectURL(imagePreviewUrl);
    setImagePreviewUrl(null);
    setImageResult(null);
    if (imageInputRef.current) imageInputRef.current.value = "";
  }

  async function handleAnalyzeImage() {
    if (!selectedProductId) { showToast("Select a product first.", "error"); return; }
    if (!imageFile) { showToast("Upload a product image first.", "error"); return; }

    setAnalyzingImage(true);
    setImageResult(null);
    try {
      const result = await analyzeProductImageApi(selectedProductId, imageFile);
      setImageResult(result);
      showToast("AI image analysis complete! Review saved to database.", "success");
    } catch (err) {
      showToast(getApiErrorMessage(err), "error");
    } finally {
      setAnalyzingImage(false);
    }
  }

  const isRunning =
    analysisStatus?.status === "running" || analysisStatus?.status === "pending";

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div className="space-y-6">
      {/* Page heading */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Upload &amp; Process Reviews</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Upload a CSV of customer reviews <strong>or</strong> a product photo — the AI will
          extract aspect-level sentiments and save the results to the database.
        </p>
      </div>

      {products.length === 0 ? (
        <EmptyState
          icon={UploadCloud}
          title="Create a product first"
          description="Go back to the Dashboard to add a product before uploading reviews or images."
          action={
            <Link
              to="/"
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
            >
              Go to Dashboard
            </Link>
          }
        />
      ) : (
        <>
          {/* ── Tab switcher ──────────────────────────────────────────────── */}
          <div className="flex gap-1 rounded-xl border border-slate-200 bg-slate-100 p-1 dark:border-slate-700 dark:bg-slate-800 w-fit">
            <button
              onClick={() => setActiveTab("csv")}
              className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-all ${
                activeTab === "csv"
                  ? "bg-white text-indigo-700 shadow dark:bg-slate-900 dark:text-indigo-400"
                  : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
              }`}
            >
              <FileSpreadsheet className="h-4 w-4" />
              📄 CSV Upload
            </button>
            <button
              onClick={() => setActiveTab("image")}
              className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-all ${
                activeTab === "image"
                  ? "bg-white text-indigo-700 shadow dark:bg-slate-900 dark:text-indigo-400"
                  : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
              }`}
            >
              <ImageIcon className="h-4 w-4" />
              🖼️ Image Upload
            </button>
          </div>

          {/* ── Shared product selector ───────────────────────────────────── */}
          <div className="max-w-sm">
            <label className="block text-sm font-medium mb-1">Target Product</label>
            <select
              value={selectedProductId}
              onChange={(e) => {
                setSelectedProductId(e.target.value);
                setCleaningReport(null);
                setImageResult(null);
              }}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            >
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.category}) — {p.total_reviews} reviews
                </option>
              ))}
            </select>
          </div>

          {/* ══════════════════════ CSV TAB ═══════════════════════════════ */}
          {activeTab === "csv" && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              {/* Upload Card */}
              <form
                onSubmit={handleUpload}
                className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
              >
                <h2 className="text-lg font-semibold flex items-center gap-2">
                  <FileSpreadsheet className="h-5 w-5 text-indigo-500" />
                  1. Upload Raw Reviews CSV
                </h2>

                <div>
                  <label className="block text-sm font-medium mb-1">CSV File</label>
                  <label className="flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed border-slate-300 bg-slate-50 p-6 text-center hover:border-indigo-400 dark:border-slate-700 dark:bg-slate-800/40">
                    <UploadCloud className="h-8 w-8 text-indigo-500" />
                    <span className="mt-2 text-sm font-medium">
                      {selectedFile ? selectedFile.name : "Click to select a .csv file"}
                    </span>
                    <span className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                      Columns: review_text (required), rating (optional), source (optional)
                    </span>
                    <input
                      type="file"
                      accept=".csv"
                      className="hidden"
                      onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                    />
                  </label>
                </div>

                <button
                  type="submit"
                  disabled={uploading || !selectedFile}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  {uploading ? "Cleaning & Uploading..." : "Upload & Clean Reviews"}
                </button>

                {cleaningReport && (
                  <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 dark:border-emerald-900 dark:bg-emerald-950/40">
                    <h3 className="text-sm font-semibold text-emerald-800 dark:text-emerald-300 flex items-center gap-1.5">
                      <CheckCircle2 className="h-4 w-4" />
                      Preprocessing Cleaning Report
                    </h3>
                    <div className="mt-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
                      {[
                        ["Total Rows", cleaningReport.total_rows, "text-slate-700 dark:text-slate-300"],
                        ["Kept Clean", cleaningReport.kept, "text-emerald-600"],
                        ["Short/Empty (<5w)", cleaningReport.removed_empty_or_short, "text-rose-600"],
                        ["Duplicates Removed", cleaningReport.removed_duplicates, "text-amber-600"],
                        ["HTML Stripped", cleaningReport.html_cleaned, "text-slate-700 dark:text-slate-300"],
                        ["Noise Cleaned", cleaningReport.noise_cleaned, "text-slate-700 dark:text-slate-300"],
                      ].map(([label, val, cls]) => (
                        <div key={label} className="rounded bg-white p-2 dark:bg-slate-900">
                          <span className="text-slate-500">{label}</span>
                          <p className={`text-base font-bold ${cls}`}>{val}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </form>

              {/* Analysis Runner Card */}
              <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <h2 className="text-lg font-semibold flex items-center gap-2">
                  <Play className="h-5 w-5 text-emerald-500" />
                  2. Run Aspect-Sentiment Extraction
                </h2>

                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Extracts canonical and emerging product aspects, classifies each as Positive,
                  Negative, or Mixed, and verifies a verbatim supporting quote from every review.
                </p>

                <label className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
                  <input
                    type="checkbox"
                    checked={reprocess}
                    onChange={(e) => setReprocess(e.target.checked)}
                    className="rounded border-slate-300 text-indigo-600"
                  />
                  Re-analyze all reviews (otherwise resumes unprocessed reviews only)
                </label>

                <button
                  type="button"
                  onClick={handleRunAnalysis}
                  disabled={starting || isRunning}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                >
                  {isRunning ? (
                    <>
                      <RefreshCw className="h-4 w-4 animate-spin" />
                      Extracting Aspects...
                    </>
                  ) : (
                    <>
                      <Play className="h-4 w-4" />
                      Run Analysis
                    </>
                  )}
                </button>

                {analysisStatus && (
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-800/50 space-y-3">
                    <div className="flex items-center justify-between text-sm">
                      <span className="font-medium">
                        Status:{" "}
                        <span className="uppercase font-semibold text-indigo-600 dark:text-indigo-400">
                          {analysisStatus.status}
                        </span>
                      </span>
                      <span className="font-mono text-xs text-slate-500">
                        {analysisStatus.processed_reviews} / {analysisStatus.total_reviews} reviews (
                        {analysisStatus.progress_percent}%)
                      </span>
                    </div>

                    <div className="h-3 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                      <div
                        className="h-full rounded-full bg-indigo-600 transition-all duration-300"
                        style={{ width: `${analysisStatus.progress_percent}%` }}
                      />
                    </div>

                    <div className="grid grid-cols-2 gap-2 text-xs text-slate-600 dark:text-slate-300 sm:grid-cols-4">
                      {[
                        ["Provider", analysisStatus.provider],
                        ["Tokens", (analysisStatus.total_tokens || 0).toLocaleString()],
                        ["Latency", `${analysisStatus.latency_seconds}s`],
                        ["Est. Cost", `$${(analysisStatus.estimated_cost_usd || 0).toFixed(4)}`],
                      ].map(([label, val]) => (
                        <div key={label}>
                          <span className="text-slate-400">{label}</span>
                          <p className="font-medium">{val}</p>
                        </div>
                      ))}
                    </div>

                    {analysisStatus.status === "completed" && (
                      <Link
                        to={`/products/${selectedProductId}`}
                        className="mt-2 inline-flex items-center gap-1.5 text-sm font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                      >
                        Open Product Insights Dashboard
                        <ArrowRight className="h-4 w-4" />
                      </Link>
                    )}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* ══════════════════════ IMAGE TAB ═════════════════════════════ */}
          {activeTab === "image" && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              {/* Left — Upload area */}
              <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <h2 className="text-lg font-semibold flex items-center gap-2">
                  <ImageIcon className="h-5 w-5 text-violet-500" />
                  Upload Product Image
                </h2>
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Drop a product photo and the AI will inspect it, infer aspects (Build Quality,
                  Camera, Display, etc.), and generate a detailed review — just like a real customer
                  would write.
                </p>

                {/* Drop zone */}
                {!imagePreviewUrl ? (
                  <label
                    onDrop={handleImageDrop}
                    onDragOver={(e) => e.preventDefault()}
                    className="flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed border-slate-300 bg-slate-50 p-10 text-center hover:border-violet-400 dark:border-slate-700 dark:bg-slate-800/40"
                  >
                    <ImageIcon className="h-10 w-10 text-violet-400" />
                    <span className="mt-2 text-sm font-medium">
                      Click or drag &amp; drop an image here
                    </span>
                    <span className="mt-1 text-xs text-slate-500">
                      JPG · PNG · WEBP — max 5 MB
                    </span>
                    <input
                      ref={imageInputRef}
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      className="hidden"
                      onChange={(e) => handleImageSelect(e.target.files?.[0])}
                    />
                  </label>
                ) : (
                  /* Preview */
                  <div className="relative">
                    <img
                      src={imagePreviewUrl}
                      alt="Product preview"
                      className="w-full max-h-72 rounded-xl object-contain border border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-800"
                    />
                    <button
                      onClick={clearImage}
                      className="absolute top-2 right-2 rounded-full bg-white/90 p-1 text-slate-600 shadow hover:bg-rose-50 hover:text-rose-600 dark:bg-slate-900/90 dark:text-slate-300"
                      title="Remove image"
                    >
                      <X className="h-4 w-4" />
                    </button>
                    <p className="mt-2 text-xs text-slate-500 truncate">{imageFile?.name}</p>
                  </div>
                )}

                {/* Analyze button */}
                <button
                  type="button"
                  onClick={handleAnalyzeImage}
                  disabled={analyzingImage || !imageFile}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-violet-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-violet-700 disabled:opacity-50"
                >
                  {analyzingImage ? (
                    <>
                      <RefreshCw className="h-4 w-4 animate-spin" />
                      AI is analyzing the image...
                    </>
                  ) : (
                    <>
                      <ImageIcon className="h-4 w-4" />
                      Analyze Image with AI
                    </>
                  )}
                </button>

                {/* Tip */}
                <p className="text-xs text-slate-400 dark:text-slate-500">
                  💡 In <strong>mock mode</strong> (default) a realistic review is generated without
                  any real AI call — perfect for demos &amp; offline use.
                </p>
              </div>

              {/* Right — Results */}
              <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <h2 className="text-lg font-semibold flex items-center gap-2">
                  <CheckCircle2 className="h-5 w-5 text-emerald-500" />
                  AI Vision Analysis Results
                </h2>

                {!imageResult && !analyzingImage && (
                  <div className="flex flex-col items-center justify-center py-16 text-slate-400 dark:text-slate-600 text-center space-y-2">
                    <ImageIcon className="h-12 w-12" />
                    <p className="text-sm">Upload an image and click <strong>Analyze</strong> to see results here.</p>
                  </div>
                )}

                {analyzingImage && (
                  <div className="flex flex-col items-center justify-center py-16 space-y-3 text-slate-500">
                    <RefreshCw className="h-10 w-10 animate-spin text-violet-500" />
                    <p className="text-sm">AI is inspecting the product image…</p>
                  </div>
                )}

                {imageResult && !analyzingImage && (
                  <div className="space-y-4">
                    {/* Keep image visible in results */}
                    {imagePreviewUrl && (
                      <img
                        src={imagePreviewUrl}
                        alt="Analyzed product"
                        className="w-full max-h-40 rounded-xl object-contain border border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-800"
                      />
                    )}

                    {/* Product description */}
                    <div>
                      <span className="text-xs font-semibold uppercase tracking-widest text-slate-400">
                        Product Description
                      </span>
                      <p className="mt-1 text-sm text-slate-700 dark:text-slate-300">
                        {imageResult.product_description}
                      </p>
                    </div>

                    {/* Overall sentiment */}
                    <div className="flex items-center gap-3">
                      <span className="text-xs font-semibold uppercase tracking-widest text-slate-400">
                        Overall Sentiment
                      </span>
                      <SentimentBadge sentiment={imageResult.overall_sentiment} />
                    </div>

                    {/* Generated review */}
                    <div>
                      <span className="text-xs font-semibold uppercase tracking-widest text-slate-400">
                        Generated Review
                      </span>
                      <blockquote className="mt-1 rounded-lg border-l-4 border-violet-400 bg-violet-50 px-4 py-3 text-sm italic text-slate-700 dark:border-violet-700 dark:bg-violet-950/30 dark:text-slate-300">
                        &ldquo;{imageResult.generated_review}&rdquo;
                      </blockquote>
                    </div>

                    {/* Aspect cards */}
                    {imageResult.inferred_aspects?.length > 0 && (
                      <div>
                        <span className="text-xs font-semibold uppercase tracking-widest text-slate-400">
                          Aspect Breakdown ({imageResult.inferred_aspects.length})
                        </span>
                        <div className="mt-2 space-y-2">
                          {imageResult.inferred_aspects.map((asp, i) => (
                            <div
                              key={i}
                              className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800"
                            >
                              <div className="flex items-center justify-between">
                                <span className="text-sm font-medium">{asp.aspect}</span>
                                <SentimentBadge sentiment={asp.sentiment} />
                              </div>
                              {asp.evidence && (
                                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 italic">
                                  &ldquo;{asp.evidence}&rdquo;
                                </p>
                              )}
                              {asp.confidence !== undefined && (
                                <ConfidenceBar value={asp.confidence} />
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Review saved badge + link */}
                    <div className="flex items-center justify-between pt-2 border-t border-slate-100 dark:border-slate-800">
                      <span className="inline-flex items-center gap-1.5 text-xs text-emerald-700 dark:text-emerald-400">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Review saved to database
                      </span>
                      <Link
                        to={`/products/${selectedProductId}`}
                        className="inline-flex items-center gap-1 text-sm font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                      >
                        View Full Insights
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
