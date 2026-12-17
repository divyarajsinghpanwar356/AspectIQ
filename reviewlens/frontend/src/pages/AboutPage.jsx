import {
  ArrowRight,
  BarChart2,
  Cpu,
  Database,
  FileText,
  Filter,
  LayoutDashboard,
} from "lucide-react";

const PIPELINE_STEPS = [
  {
    title: "1. Review Collection",
    desc: "Ingest raw CSV customer reviews (review_text, optional rating & source) across products.",
    icon: FileText,
    color: "bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-950/50 dark:text-sky-300 dark:border-sky-900",
  },
  {
    title: "2. Preprocessing",
    desc: "Strip HTML/entities, normalize noise & emojis, filter <5-word reviews, and deduplicate.",
    icon: Filter,
    color: "bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-950/50 dark:text-indigo-300 dark:border-indigo-900",
  },
  {
    title: "3. LLM Extraction",
    desc: "Single reusable few-shot prompt (Claude, Gemini, or Mock) outputs strict JSON + verbatim quotes.",
    icon: Cpu,
    color: "bg-violet-50 text-violet-700 border-violet-200 dark:bg-violet-950/50 dark:text-violet-300 dark:border-violet-900",
  },
  {
    title: "4. Structured Store",
    desc: "Normalize aspect synonyms, fuzzy-verify quotes, cache hashes, and save per review in SQLite/PostgreSQL.",
    icon: Database,
    color: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-900",
  },
  {
    title: "5. Aggregation Engine",
    desc: "Compute Positive/Negative/Mixed percentages, net sentiment score, top quotes, and aspect winners.",
    icon: BarChart2,
    color: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-900",
  },
  {
    title: "6. Comparative Dashboard",
    desc: "Interactive stacked bars, radar comparison, drill-down quote evidence, and VADER evaluation.",
    icon: LayoutDashboard,
    color: "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-900",
  },
];

export default function AboutPage() {
  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">About AspectIQ Architecture</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          End-to-end architecture and engineering design choices behind AspectIQ.
        </p>
      </div>

      {/* Pipeline Block Diagram */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-base font-semibold mb-5">End-to-End Processing Pipeline</h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {PIPELINE_STEPS.map((step, idx) => {
            const Icon = step.icon;
            return (
              <div
                key={step.title}
                className={`relative rounded-xl border p-4 ${step.color}`}
              >
                <div className="flex items-center justify-between">
                  <Icon className="h-5 w-5" />
                  {idx < PIPELINE_STEPS.length - 1 && (
                    <ArrowRight className="hidden lg:block h-4 w-4 opacity-50" />
                  )}
                </div>
                <h3 className="mt-3 text-sm font-bold">{step.title}</h3>
                <p className="mt-1 text-xs leading-relaxed opacity-90">{step.desc}</p>
              </div>
            );
          })}
        </div>
      </div>

      {/* Engineering Highlights */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h3 className="text-base font-semibold">Why Few-Shot LLM Over Lexicons (VADER)?</h3>
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
            Lexicon tools like VADER compute a single sentiment score for the entire review.
            When a customer writes <em>&ldquo;Amazing camera, terrible battery&rdquo;</em>, VADER
            averages both into a muddy neutral/positive score. AspectIQ uses one domain-agnostic
            few-shot prompt to separate each aspect, handle Mixed opinions within an aspect, and
            detect implicit mentions without training custom classifiers per category.
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h3 className="text-base font-semibold">Explainability, Reliability &amp; Cost Control</h3>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-slate-600 dark:text-slate-400">
            <li>
              <strong>Quote Verification:</strong> Every extracted quote is checked against the
              cleaned review text using substring and fuzzy matching to flag hallucinated evidence.
            </li>
            <li>
              <strong>Strict JSON + Retries:</strong> Pydantic v2 validates outputs with exponential
              backoff retries and per-review persistence for resumable batch jobs.
            </li>
            <li>
              <strong>Hash Caching:</strong> Reviews are hashed with the prompt version so repeat runs
              reuse cached responses at zero token cost.
            </li>
          </ul>
        </div>
      </div>
    </div>
  );
}
