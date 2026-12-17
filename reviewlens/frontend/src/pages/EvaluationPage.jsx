import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Clock, Coins, Play, Target } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  fetchEvaluationReport,
  getApiErrorMessage,
  runEvaluation,
} from "../api/client";
import { ChartSkeleton, EmptyState } from "../components/Skeletons";
import { useToast } from "../components/ToastContext";

const CM_COLS = ["Positive", "Negative", "Mixed", "Not Mentioned"];
const CM_ROWS = ["Positive", "Negative", "Mixed"];

export default function EvaluationPage() {
  const { showToast } = useToast();
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);

  const loadExisting = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchEvaluationReport();
      setReport(data);
    } catch {
      setReport(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadExisting();
  }, [loadExisting]);

  async function handleRunEvaluation() {
    setRunning(true);
    try {
      const data = await runEvaluation();
      setReport(data);
      showToast("Evaluation completed against gold human annotations.", "success");
    } catch (err) {
      showToast(getApiErrorMessage(err), "error");
    } finally {
      setRunning(false);
    }
  }

  const accuracyChartData = report
    ? [
        {
          name: "AspectIQ LLM",
          accuracy: report.llm_metrics.accuracy_pct,
          macroF1: Math.round(report.llm_metrics.macro_f1 * 1000) / 10,
          fill: "#6366f1",
        },
        {
          name: "VADER Baseline",
          accuracy: report.vader_metrics.accuracy_pct,
          macroF1: Math.round(report.vader_metrics.macro_f1 * 1000) / 10,
          fill: "#94a3b8",
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Evaluation &amp; VADER Baseline</h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Benchmark LLM aspect-level extraction against human-annotated gold labels and a document-level VADER lexicon baseline.
          </p>
        </div>
        <button
          type="button"
          onClick={handleRunEvaluation}
          disabled={running}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          <Play className="h-4 w-4" />
          {running ? "Evaluating..." : "Run Evaluation"}
        </button>
      </div>

      {loading ? (
        <ChartSkeleton />
      ) : !report ? (
        <EmptyState
          icon={Target}
          title="No evaluation run yet"
          description="Click 'Run Evaluation' above after loading sample reviews (and gold_labels.csv) to compute accuracy, F1, confusion matrix, and VADER comparison."
          action={
            <button
              type="button"
              onClick={handleRunEvaluation}
              disabled={running}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
            >
              Run Evaluation Now
            </button>
          }
        />
      ) : (
        <>
          {/* Summary KPI Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <p className="text-xs text-slate-500">LLM Agreement vs Gold</p>
              <p className="mt-1 text-2xl font-bold text-indigo-600 dark:text-indigo-400">
                {report.llm_metrics.accuracy_pct}%
              </p>
              <span
                className={`mt-1 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${
                  report.meets_target_85
                    ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                    : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                }`}
              >
                <CheckCircle2 className="h-3 w-3" />
                {report.meets_target_85 ? "Meets >=85% target" : "Below 85% target"}
              </span>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <p className="text-xs text-slate-500">VADER Baseline Accuracy</p>
              <p className="mt-1 text-2xl font-bold">{report.vader_metrics.accuracy_pct}%</p>
              <p className="text-xs text-emerald-600 font-medium">
                LLM Gain: {report.accuracy_gain_pct >= 0 ? "+" : ""}
                {report.accuracy_gain_pct}%
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <p className="text-xs text-slate-500">Sample Size Evaluated</p>
              <p className="mt-1 text-2xl font-bold">{report.evaluated_reviews} reviews</p>
              <p className="text-xs text-slate-400">{report.evaluated_pairs} aspect-sentiment pairs</p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <p className="text-xs text-slate-500">Speed &amp; Cost / 1k Reviews</p>
              <p className="mt-1 text-sm font-semibold flex items-center gap-1.5">
                <Clock className="h-4 w-4 text-indigo-500" />
                LLM: {report.llm_metrics.time_per_1000_reviews_sec}s vs VADER:{" "}
                {report.vader_metrics.time_per_1000_reviews_sec}s
              </p>
              <p className="mt-1 text-xs text-slate-500 flex items-center gap-1">
                <Coins className="h-3.5 w-3.5 text-amber-500" />
                Cost/1k: ${report.llm_metrics.cost_per_1000_reviews_usd.toFixed(4)} (VADER: $0.00)
              </p>
            </div>
          </div>

          {/* Accuracy Bar Chart + Per-Class F1 Table */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="text-base font-semibold mb-3">
                Accuracy Comparison: AspectIQ LLM vs VADER
              </h2>
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={accuracyChartData} margin={{ top: 10, right: 20, left: 0, bottom: 5 }}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="name" />
                    <YAxis domain={[0, 100]} unit="%" />
                    <Tooltip formatter={(val) => `${val}%`} />
                    <Bar dataKey="accuracy" name="Exact-Match Accuracy %" radius={[6, 6, 0, 0]}>
                      {accuracyChartData.map((entry) => (
                        <Cell key={entry.name} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="text-base font-semibold mb-3">
                Per-Class Precision / Recall / F1 (LLM vs VADER)
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500 dark:bg-slate-800/70">
                    <tr>
                      <th className="px-3 py-2">Class</th>
                      <th className="px-3 py-2">Support</th>
                      <th className="px-3 py-2">LLM P / R / F1</th>
                      <th className="px-3 py-2">VADER F1</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {report.llm_metrics.class_metrics.map((cm, idx) => {
                      const vaderCm = report.vader_metrics.class_metrics[idx];
                      return (
                        <tr key={cm.label}>
                          <td className="px-3 py-2.5 font-semibold">{cm.label}</td>
                          <td className="px-3 py-2.5">{cm.support}</td>
                          <td className="px-3 py-2.5 font-mono text-xs">
                            {cm.precision.toFixed(2)} / {cm.recall.toFixed(2)} /{" "}
                            <strong className="text-indigo-600 dark:text-indigo-400">
                              {cm.f1.toFixed(2)}
                            </strong>
                          </td>
                          <td className="px-3 py-2.5 font-mono text-xs text-slate-500">
                            {vaderCm ? vaderCm.f1.toFixed(2) : "—"}
                          </td>
                        </tr>
                      );
                    })}
                    <tr className="bg-slate-50/70 dark:bg-slate-800/40 font-semibold">
                      <td className="px-3 py-2.5">Macro-F1</td>
                      <td className="px-3 py-2.5">{report.evaluated_pairs}</td>
                      <td className="px-3 py-2.5 font-mono text-indigo-600 dark:text-indigo-400">
                        {report.llm_metrics.macro_f1.toFixed(4)}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-slate-500">
                        {report.vader_metrics.macro_f1.toFixed(4)}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Confusion Matrix */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="text-base font-semibold mb-3">
              LLM Confusion Matrix (Rows = Human Gold Label, Columns = Predicted Label)
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-center text-sm border-collapse">
                <thead>
                  <tr className="bg-slate-50 text-xs uppercase text-slate-500 dark:bg-slate-800/70">
                    <th className="px-4 py-2 text-left">Gold \ Predicted</th>
                    {CM_COLS.map((col) => (
                      <th key={col} className="px-4 py-2">
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {CM_ROWS.map((goldLbl) => (
                    <tr key={goldLbl}>
                      <td className="px-4 py-2.5 text-left font-semibold">{goldLbl}</td>
                      {CM_COLS.map((predLbl) => {
                        const val = report.llm_metrics.confusion_matrix[goldLbl]?.[predLbl] ?? 0;
                        const isDiag = goldLbl === predLbl;
                        return (
                          <td
                            key={predLbl}
                            className={`px-4 py-2.5 font-mono ${
                              isDiag
                                ? "bg-emerald-50 font-bold text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300"
                                : val > 0
                                ? "text-rose-600 dark:text-rose-400"
                                : "text-slate-400"
                            }`}
                          >
                            {val}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
