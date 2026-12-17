import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  Quote,
  ShieldAlert,
  ShieldCheck,
  ThumbsDown,
  ThumbsUp,
  X,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  fetchAspectDrilldown,
  fetchProductInsights,
  getApiErrorMessage,
} from "../api/client";
import { ChartSkeleton, EmptyState } from "../components/Skeletons";
import { useToast } from "../components/ToastContext";
import { downloadCsv } from "../utils/csvExport";

function HighlightedQuote({ text, quote }) {
  if (!quote || !text) return <span>{text}</span>;
  const idx = text.toLowerCase().indexOf(quote.toLowerCase());
  if (idx === -1) return <span>{text}</span>;

  const before = text.slice(0, idx);
  const match = text.slice(idx, idx + quote.length);
  const after = text.slice(idx + quote.length);
  return (
    <span>
      {before}
      <mark className="rounded bg-amber-200 px-1 py-0.5 font-medium text-slate-900 dark:bg-amber-500/40 dark:text-amber-100">
        {match}
      </mark>
      {after}
    </span>
  );
}

const SENTIMENT_BADGE = {
  Positive: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300",
  Negative: "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-300",
  Mixed: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300",
};

export default function ProductInsightsPage() {
  const { id } = useParams();
  const { showToast } = useToast();

  const [insights, setInsights] = useState(null);
  const [loading, setLoading] = useState(true);
  const [drilldown, setDrilldown] = useState(null);
  const [loadingDrill, setLoadingDrill] = useState(false);

  const loadInsights = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchProductInsights(id);
      setInsights(data);
    } catch (err) {
      showToast(getApiErrorMessage(err), "error");
    } finally {
      setLoading(false);
    }
  }, [id, showToast]);

  useEffect(() => {
    loadInsights();
  }, [loadInsights]);

  async function openAspectDrawer(aspect) {
    setLoadingDrill(true);
    setDrilldown({ aspect, items: [], loading: true });
    try {
      const data = await fetchAspectDrilldown(id, aspect);
      setDrilldown(data);
    } catch (err) {
      showToast(getApiErrorMessage(err), "error");
      setDrilldown(null);
    } finally {
      setLoadingDrill(false);
    }
  }

  function handleExportCsv() {
    if (!insights || insights.aspects.length === 0) return;
    const rows = insights.aspects.map((a) => ({
      product: insights.product_name,
      aspect: a.aspect,
      mention_count: a.mention_count,
      positive_count: a.positive_count,
      mixed_count: a.mixed_count,
      negative_count: a.negative_count,
      positive_pct: a.positive_pct,
      mixed_pct: a.mixed_pct,
      negative_pct: a.negative_pct,
      net_sentiment_score: a.net_sentiment_score,
      top_positive_quote: a.top_positive_quotes[0] || "",
      top_negative_quote: a.top_negative_quotes[0] || "",
    }));
    downloadCsv(`${insights.product_name.replaceAll(" ", "_")}_insights.csv`, rows);
    showToast("Exported aspect insights CSV.", "success");
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <ChartSkeleton />
        <ChartSkeleton />
      </div>
    );
  }

  if (!insights) {
    return (
      <EmptyState
        title="Product not found"
        description="Return to the dashboard to select a valid product."
        action={
          <Link to="/" className="rounded-lg bg-indigo-600 px-4 py-2 text-sm text-white">
            Back to Dashboard
          </Link>
        }
      />
    );
  }

  const totalPos = insights.aspects.reduce((s, a) => s + a.positive_count, 0);
  const totalMix = insights.aspects.reduce((s, a) => s + a.mixed_count, 0);
  const totalNeg = insights.aspects.reduce((s, a) => s + a.negative_count, 0);
  const pieData = [
    { name: "Positive", value: totalPos, color: "#10b981" },
    { name: "Mixed", value: totalMix, color: "#f59e0b" },
    { name: "Negative", value: totalNeg, color: "#ef4444" },
  ].filter((d) => d.value > 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            to="/"
            className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All Products
          </Link>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">
            {insights.product_name}{" "}
            <span className="text-sm font-normal text-slate-500">({insights.category})</span>
          </h1>
        </div>
        <div className="flex items-center gap-2">
          <Link
            to={`/upload?productId=${insights.product_id}`}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            Upload / Re-run
          </Link>
          <button
            type="button"
            onClick={handleExportCsv}
            disabled={insights.aspects.length === 0}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <Download className="h-4 w-4" />
            Export results as CSV
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">Total Reviews</p>
          <p className="mt-1 text-2xl font-bold">{insights.total_reviews}</p>
          <p className="text-xs text-slate-400">{insights.processed_reviews} analyzed</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">Aspects Discovered</p>
          <p className="mt-1 text-2xl font-bold">{insights.aspects_found}</p>
        </div>
        <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-4 dark:border-emerald-900 dark:bg-emerald-950/30">
          <p className="text-xs text-emerald-700 dark:text-emerald-300 flex items-center gap-1">
            <ThumbsUp className="h-3.5 w-3.5" /> Best Aspect
          </p>
          <p className="mt-1 text-2xl font-bold text-emerald-700 dark:text-emerald-300">
            {insights.best_aspect || "—"}
          </p>
        </div>
        <div className="rounded-xl border border-rose-200 bg-rose-50/50 p-4 dark:border-rose-900 dark:bg-rose-950/30">
          <p className="text-xs text-rose-700 dark:text-rose-300 flex items-center gap-1">
            <ThumbsDown className="h-3.5 w-3.5" /> Worst Aspect
          </p>
          <p className="mt-1 text-2xl font-bold text-rose-700 dark:text-rose-300">
            {insights.worst_aspect || "—"}
          </p>
        </div>
      </div>

      {insights.aspects.length === 0 ? (
        <EmptyState
          icon={Quote}
          title="No extracted aspects yet"
          description="Upload reviews and run analysis on the Upload & Process page to view aspect charts and quotes."
          action={
            <Link
              to={`/upload?productId=${insights.product_id}`}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
            >
              Upload & Analyze Reviews
            </Link>
          }
        />
      ) : (
        <>
          {/* Charts Row */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="lg:col-span-2 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="text-base font-semibold mb-3">
                Aspect Sentiment Breakdown (% Positive / Mixed / Negative)
              </h2>
              <div className="h-96 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={insights.aspects}
                    layout="vertical"
                    margin={{ top: 5, right: 20, left: 30, bottom: 5 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis type="number" domain={[0, 100]} unit="%" />
                    <YAxis dataKey="aspect" type="category" width={110} tick={{ fontSize: 12 }} />
                    <Tooltip formatter={(val) => `${val}%`} />
                    <Legend />
                    <Bar dataKey="positive_pct" name="Positive %" stackId="a" fill="#10b981" />
                    <Bar dataKey="mixed_pct" name="Mixed %" stackId="a" fill="#f59e0b" />
                    <Bar dataKey="negative_pct" name="Negative %" stackId="a" fill="#ef4444" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="text-base font-semibold mb-3">Overall Aspect Mentions</h2>
              <div className="h-80 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={pieData}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={55}
                      outerRadius={95}
                      paddingAngle={3}
                    >
                      {pieData.map((entry) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Clickable Aspect Table */}
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
            <div className="border-b border-slate-200 px-5 py-4 dark:border-slate-800">
              <h2 className="text-base font-semibold">
                Aspect Details{" "}
                <span className="text-xs font-normal text-slate-500">
                  (Click any aspect row to inspect supporting review quotes)
                </span>
              </h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500 dark:bg-slate-800/70 dark:text-slate-400">
                  <tr>
                    <th className="px-4 py-3">Aspect</th>
                    <th className="px-4 py-3">Mentions</th>
                    <th className="px-4 py-3">Pos / Mix / Neg</th>
                    <th className="px-4 py-3">Net Score</th>
                    <th className="px-4 py-3">Sample Evidence</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {insights.aspects.map((row) => (
                    <tr
                      key={row.aspect}
                      onClick={() => openAspectDrawer(row.aspect)}
                      className="cursor-pointer transition hover:bg-indigo-50/60 dark:hover:bg-slate-800/60"
                    >
                      <td className="px-4 py-3 font-semibold text-indigo-600 dark:text-indigo-400">
                        {row.aspect}
                      </td>
                      <td className="px-4 py-3">{row.mention_count}</td>
                      <td className="px-4 py-3 text-xs">
                        <span className="text-emerald-600 font-medium">{row.positive_pct}%</span> /{" "}
                        <span className="text-amber-600 font-medium">{row.mixed_pct}%</span> /{" "}
                        <span className="text-rose-600 font-medium">{row.negative_pct}%</span>
                      </td>
                      <td className="px-4 py-3 font-mono font-semibold">
                        {row.net_sentiment_score >= 0 ? "+" : ""}
                        {row.net_sentiment_score.toFixed(2)}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300 max-w-md truncate">
                        {row.top_positive_quotes[0]
                          ? `"${row.top_positive_quotes[0]}"`
                          : row.top_negative_quotes[0]
                          ? `"${row.top_negative_quotes[0]}"`
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {/* Drill-down Drawer / Modal */}
      {drilldown && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/60">
          <div className="flex h-full w-full max-w-2xl flex-col bg-white shadow-2xl dark:bg-slate-900">
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-800">
              <div>
                <h3 className="text-lg font-bold">
                  {drilldown.aspect} — Supporting Reviews
                </h3>
                {!loadingDrill && (
                  <p className="text-xs text-slate-500">
                    {drilldown.total_mentions} mentions for {insights.product_name}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => setDrilldown(null)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-4">
              {loadingDrill ? (
                <p className="text-sm text-slate-500">Loading reviews...</p>
              ) : drilldown.items.length === 0 ? (
                <p className="text-sm text-slate-500">No reviews found for this aspect.</p>
              ) : (
                drilldown.items.map((item) => (
                  <div
                    key={`${item.review_id}-${item.evidence_quote}`}
                    className="rounded-xl border border-slate-200 p-4 dark:border-slate-800"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                            SENTIMENT_BADGE[item.sentiment] || ""
                          }`}
                        >
                          {item.sentiment}
                        </span>
                        <span className="inline-flex items-center gap-1 text-xs text-slate-500">
                          {item.quote_verified ? (
                            <>
                              <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" />
                              Quote verified
                            </>
                          ) : (
                            <>
                              <ShieldAlert className="h-3.5 w-3.5 text-amber-500" />
                              Fuzzy/unverified
                            </>
                          )}
                        </span>
                      </div>
                      <span className="text-xs text-slate-400">
                        Review #{item.review_id}
                        {item.rating !== null ? ` • ★ ${item.rating}` : ""}
                      </span>
                    </div>
                    <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-200">
                      <HighlightedQuote text={item.clean_text} quote={item.evidence_quote} />
                    </p>
                    <p className="mt-2 text-xs text-slate-500 flex items-center gap-1">
                      <CheckCircle2 className="h-3.5 w-3.5 text-indigo-500" />
                      Evidence: &ldquo;{item.evidence_quote}&rdquo;
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
