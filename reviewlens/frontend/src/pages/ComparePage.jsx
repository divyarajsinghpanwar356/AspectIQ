import { useCallback, useEffect, useState } from "react";
import { Award, Download, GitCompare } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  fetchComparison,
  fetchProducts,
  getApiErrorMessage,
} from "../api/client";
import { ChartSkeleton, EmptyState } from "../components/Skeletons";
import { useToast } from "../components/ToastContext";
import { downloadCsv } from "../utils/csvExport";

const COLORS = ["#6366f1", "#10b981", "#f59e0b", "#ec4899"];

export default function ComparePage() {
  const { showToast } = useToast();
  const [products, setProducts] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [comparison, setComparison] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetchProducts()
      .then((list) => {
        setProducts(list);
        const analyzed = list.filter((p) => p.aspects_found > 0);
        const defaults = (analyzed.length >= 2 ? analyzed : list).slice(0, 3).map((p) => p.id);
        setSelectedIds(defaults);
      })
      .catch((err) => showToast(getApiErrorMessage(err), "error"));
  }, [showToast]);

  const loadComparison = useCallback(
    async (ids) => {
      if (ids.length < 2) {
        setComparison(null);
        return;
      }
      setLoading(true);
      try {
        const data = await fetchComparison(ids);
        setComparison(data);
      } catch (err) {
        showToast(getApiErrorMessage(err), "error");
      } finally {
        setLoading(false);
      }
    },
    [showToast]
  );

  useEffect(() => {
    if (selectedIds.length >= 2) {
      loadComparison(selectedIds);
    } else {
      setComparison(null);
    }
  }, [selectedIds, loadComparison]);

  function toggleProduct(pid) {
    setSelectedIds((prev) => {
      if (prev.includes(pid)) {
        return prev.filter((id) => id !== pid);
      }
      if (prev.length >= 4) {
        showToast("Select up to 4 products at a time.", "error");
        return prev;
      }
      return [...prev, pid];
    });
  }

  function handleExportCsv() {
    if (!comparison || comparison.rows.length === 0) return;
    const rows = comparison.rows.map((r) => {
      const entry = { aspect: r.aspect, winner: r.winner_product_name || "" };
      comparison.products.forEach((p) => {
        entry[`${p.name}_net_score`] = r.scores_by_product[p.id] ?? 0;
        entry[`${p.name}_positive_pct`] = r.positive_pct_by_product[p.id] ?? 0;
        entry[`${p.name}_mentions`] = r.mention_count_by_product[p.id] ?? 0;
      });
      return entry;
    });
    downloadCsv("aspectiq_product_comparison.csv", rows);
    showToast("Exported comparison CSV.", "success");
  }

  // Transform API rows into Recharts-friendly objects keyed by product name
  const chartData =
    comparison?.rows.map((row) => {
      const point = { aspect: row.aspect };
      comparison.products.forEach((p) => {
        point[p.name] = row.positive_pct_by_product[p.id] ?? 0;
      });
      return point;
    }) || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Compare Products</h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Select 2 to 4 products to compare aspect-level sentiment side by side.
          </p>
        </div>
        <button
          type="button"
          onClick={handleExportCsv}
          disabled={!comparison || comparison.rows.length === 0}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          <Download className="h-4 w-4" />
          Export results as CSV
        </button>
      </div>

      {/* Multi-select Product Pills */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-3">
          Select Products ({selectedIds.length} selected, min 2 / max 4)
        </p>
        <div className="flex flex-wrap gap-2">
          {products.map((p) => {
            const active = selectedIds.includes(p.id);
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => toggleProduct(p.id)}
                className={`rounded-full border px-3.5 py-1.5 text-sm font-medium transition ${
                  active
                    ? "border-indigo-600 bg-indigo-600 text-white"
                    : "border-slate-300 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                }`}
              >
                {p.name} ({p.aspects_found} aspects)
              </button>
            );
          })}
        </div>
      </div>

      {selectedIds.length < 2 ? (
        <EmptyState
          icon={GitCompare}
          title="Select at least 2 products"
          description="Choose 2 to 4 analyzed products above to render the grouped bar chart, radar chart, and winner table."
        />
      ) : loading ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <ChartSkeleton />
          <ChartSkeleton />
        </div>
      ) : comparison && comparison.rows.length === 0 ? (
        <EmptyState
          icon={GitCompare}
          title="No aspect data yet"
          description="Run extraction on the selected products before comparing them."
        />
      ) : (
        comparison && (
          <>
            {/* Grouped Bar + Radar Charts */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
                <h2 className="text-base font-semibold mb-3">
                  Grouped Bar Chart — Positive Sentiment % by Aspect
                </h2>
                <div className="h-96 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData} margin={{ top: 10, right: 15, left: 0, bottom: 35 }}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                      <XAxis
                        dataKey="aspect"
                        angle={-25}
                        textAnchor="end"
                        interval={0}
                        height={60}
                        tick={{ fontSize: 11 }}
                      />
                      <YAxis domain={[0, 100]} unit="%" />
                      <Tooltip formatter={(val) => `${val}%`} />
                      <Legend />
                      {comparison.products.map((prod, idx) => (
                        <Bar
                          key={prod.id}
                          dataKey={prod.name}
                          fill={COLORS[idx % COLORS.length]}
                          radius={[4, 4, 0, 0]}
                        />
                      ))}
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
                <h2 className="text-base font-semibold mb-3">
                  Radar Chart — Aspect Footprint (% Positive)
                </h2>
                <div className="h-96 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <RadarChart data={chartData} outerRadius="72%">
                      <PolarGrid opacity={0.35} />
                      <PolarAngleAxis dataKey="aspect" tick={{ fontSize: 11 }} />
                      <PolarRadiusAxis domain={[0, 100]} tick={{ fontSize: 10 }} />
                      {comparison.products.map((prod, idx) => (
                        <Radar
                          key={prod.id}
                          name={prod.name}
                          dataKey={prod.name}
                          stroke={COLORS[idx % COLORS.length]}
                          fill={COLORS[idx % COLORS.length]}
                          fillOpacity={0.2}
                        />
                      ))}
                      <Legend />
                      <Tooltip formatter={(val) => `${val}%`} />
                    </RadarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            {/* Winner-per-Aspect Table */}
            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
              <div className="border-b border-slate-200 px-5 py-4 dark:border-slate-800">
                <h2 className="text-base font-semibold flex items-center gap-2">
                  <Award className="h-5 w-5 text-emerald-500" />
                  Winner-Per-Aspect Matrix (Net Sentiment Score &amp; Positive %)
                </h2>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500 dark:bg-slate-800/70 dark:text-slate-400">
                    <tr>
                      <th className="px-4 py-3">Aspect</th>
                      {comparison.products.map((p) => (
                        <th key={p.id} className="px-4 py-3">
                          {p.name}
                        </th>
                      ))}
                      <th className="px-4 py-3">Winner</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {comparison.rows.map((row) => (
                      <tr key={row.aspect}>
                        <td className="px-4 py-3 font-semibold">{row.aspect}</td>
                        {comparison.products.map((p) => {
                          const isWinner = row.winner_product_id === p.id;
                          const net = row.scores_by_product[p.id] ?? 0;
                          const posPct = row.positive_pct_by_product[p.id] ?? 0;
                          const mentions = row.mention_count_by_product[p.id] ?? 0;
                          return (
                            <td
                              key={p.id}
                              className={`px-4 py-3 font-mono text-xs ${
                                isWinner
                                  ? "bg-emerald-50 font-bold text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                                  : "text-slate-600 dark:text-slate-300"
                              }`}
                            >
                              {mentions > 0 ? (
                                <>
                                  {net >= 0 ? "+" : ""}
                                  {net.toFixed(2)} ({posPct}% pos, n={mentions})
                                </>
                              ) : (
                                <span className="text-slate-400">No mentions</span>
                              )}
                            </td>
                          );
                        })}
                        <td className="px-4 py-3">
                          {row.winner_product_name ? (
                            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                              <Award className="h-3 w-3" />
                              {row.winner_product_name}
                            </span>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )
      )}
    </div>
  );
}
