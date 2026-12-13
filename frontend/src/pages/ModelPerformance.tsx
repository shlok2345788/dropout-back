import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import { useActiveModels, useJobs, useModels } from "../api/hooks";
import type { AtThreshold, ModelMetadata } from "../api/types";
import { useAuth } from "../auth";
import { axisProps, Tooltip } from "../components/charts";
import { PageHeader } from "../components/Layout";
import { Empty, ErrorState, Kpi, Panel, QueryState, Tabs } from "../components/ui";
import { ACCENT, dateTime, dec, GRID, int, MODEL_LABEL, pct, STAGE_LABEL } from "../format";

export default function ModelPerformance() {
  const active = useActiveModels();
  const [stage, setStage] = useState<"semester_1" | "enrolment">("semester_1");
  return (
    <>
      <PageHeader title="ML model performance" crumb="System">
        How the risk models were trained and how well they performed on held-out data.
      </PageHeader>
      <div className="page">
        <Tabs value={stage} onChange={setStage} options={[{ value: "semester_1", label: STAGE_LABEL.semester_1 }, { value: "enrolment", label: STAGE_LABEL.enrolment }]} />
        <QueryState q={active} rows={8}>
          {(m) => m[stage] ? <ModelView m={m[stage]} /> : <Panel><Empty title="No active model for this stage" /></Panel>}
        </QueryState>
        <Versions />
      </div>
    </>
  );
}

function ModelView({ m }: { m: ModelMetadata }) {
  const t = m.test;
  return (
    <>
      <div className="grid cols-5">
        <Kpi label="Selected model" value={<span style={{ fontSize: 18 }}>{MODEL_LABEL[m.model_type]}</span>} foot={`Trained ${dateTime(m.created_at)}`} />
        <Kpi label="ROC-AUC (test)" value={dec(t.medium.roc_auc, 3)} foot="Ranking quality; 0.5 = chance" />
        <Kpi label="PR-AUC (test)" value={dec(t.medium.pr_auc, 3)} foot={`Base dropout rate ${pct(t.medium.base_rate)}`} />
        <Kpi label="Brier score (test)" value={dec(t.medium.brier, 3)} foot="Probability accuracy; lower is better" />
        <Kpi label="Test set" value={int(m.dataset.test_rows)} foot={`${int(m.dataset.train_rows)} training rows`} />
      </div>

      <div className="grid cols-2">
        <Panel title="Performance at the risk-band cut-offs" description="Held-out test set, used once after model selection">
          <CutoffTable rows={[["Medium or above", t.medium.at_threshold], ["High", t.high.at_threshold], ["Reference: 0.5", t["at_0.5"]]]} />
          <div className="grid cols-2" style={{ marginTop: 14 }}>
            <Confusion title="Medium or above" a={t.medium.at_threshold} />
            <Confusion title="High" a={t.high.at_threshold} />
          </div>
        </Panel>
        <Panel title="Model comparison (5-fold cross-validation)" description="Training split only; selection by PR-AUC, ties to the more interpretable model">
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Model</th><th className="r">PR-AUC</th><th className="r">ROC-AUC</th><th className="r">Precision@0.5</th><th className="r">Recall@0.5</th><th className="r">F1@0.5</th></tr></thead>
            <tbody>{Object.entries(m.cv).map(([name, s]) => (
              <tr key={name} style={name === m.model_type ? { background: "var(--accent-soft)" } : undefined}>
                <td>{MODEL_LABEL[name]}{name === m.model_type && <span className="tag" style={{ marginLeft: 6 }}>Selected</span>}</td>
                <td className="r">{dec(s.pr_auc.mean, 3)} <span className="subtle">± {dec(s.pr_auc.std, 3)}</span></td>
                <td className="r">{dec(s.roc_auc.mean, 3)} <span className="subtle">± {dec(s.roc_auc.std, 3)}</span></td>
                <td className="r">{dec(s["precision@0.5"].mean, 3)}</td><td className="r">{dec(s["recall@0.5"].mean, 3)}</td><td className="r">{dec(s["f1@0.5"].mean, 3)}</td>
              </tr>))}
            </tbody>
          </table></div>
        </Panel>
      </div>

      <div className="grid cols-3">
        <Curve title="ROC curve" x="False-positive rate" y="True-positive rate" data={t.curves.roc} />
        <Curve title="Precision–recall curve" x="Recall" y="Precision" data={t.curves.pr} />
        <Panel title="Calibration" description="Predicted vs observed dropout rate (test deciles)">
          <div style={{ height: 220 }}>
            <ResponsiveContainer>
              <LineChart data={t.curves.calibration} margin={{ top: 8, right: 12, left: 0, bottom: 14 }}>
                <CartesianGrid stroke={GRID} />
                <XAxis type="number" dataKey="predicted" domain={[0, 1]} {...axisProps} tickFormatter={(v: number) => pct(v)} label={{ value: "Predicted", position: "insideBottom", offset: -8, fill: "#8a93a3", fontSize: 11 }} />
                <YAxis type="number" domain={[0, 1]} {...axisProps} width={44} tickFormatter={(v: number) => pct(v)} />
                <RTooltip content={<Tooltip format={(v) => pct(Number(v))} title={(_, p) => `Predicted ${pct(Number(p?.predicted))}`} />} />
                <Line data={[{ predicted: 0, observed: 0 }, { predicted: 1, observed: 1 }]} dataKey="observed" stroke="#c9ced8" strokeWidth={1} dot={false} legendType="none" name="Perfect calibration" isAnimationActive={false} />
                <Line dataKey="observed" name="Observed" stroke={ACCENT} strokeWidth={2} dot={{ r: 4, strokeWidth: 2, stroke: "#fff" }} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <p className="subtle" style={{ margin: 0 }}>Grey diagonal: perfect calibration.</p>
        </Panel>
      </div>

      <div className="grid cols-2">
        <Panel title="Global feature importance" description={`Mean absolute SHAP value on the test set (${m.explanation_units})`}>
          <div style={{ height: Math.max(240, m.feature_importance.length * 22) }}>
            <ResponsiveContainer>
              <BarChart data={m.feature_importance} layout="vertical" margin={{ top: 0, right: 16, left: 8, bottom: 0 }} barCategoryGap={4}>
                <CartesianGrid stroke={GRID} horizontal={false} />
                <XAxis type="number" {...axisProps} />
                <YAxis type="category" dataKey="label" {...axisProps} width={210} />
                <RTooltip cursor={{ fill: "#f2f4f7" }} content={<Tooltip format={(v) => dec(Number(v), 4)} />} />
                <Bar dataKey="mean_abs_shap" name="Mean |SHAP|" fill={ACCENT} radius={[0, 4, 4, 0]} maxBarSize={16} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <div className="stack" style={{ gap: 16 }}>
          <Panel title="Subgroup check" description={`Test set at the Medium cut-off (${pct(m.fairness.threshold)}). These attributes are not model inputs.`} flush>
            <div className="table-wrap"><table className="data">
              <thead><tr><th>Group</th><th className="r">n</th><th className="r">Dropout rate</th><th className="r">Recall</th><th className="r">Precision</th><th className="r">False-positive rate</th></tr></thead>
              <tbody>{(["gender", "age_band", "scholarship"] as const).flatMap((attr) => m.fairness[attr].map((r) => (
                <tr key={attr + r.group}><td><span className="subtle">{attr.replace("_", " ")}:</span> {r.group}</td><td className="r">{r.n}</td><td className="r">{pct(r.dropout_rate)}</td>
                  <td className="r">{dec(r.recall, 2)}</td><td className="r">{dec(r.precision, 2)}</td><td className="r">{dec(r.false_positive_rate, 2)}</td></tr>
              )))}</tbody>
            </table></div>
          </Panel>
          {m.ablation_financial && (
            <Panel title="Fee and debt status ablation" description="Cross-validated effect of removing these inputs">
              <p style={{ margin: 0 }}>PR-AUC {dec(m.ablation_financial.cv_pr_auc_with, 3)} → {dec(m.ablation_financial.cv_pr_auc_without, 3)}; ROC-AUC {dec(m.ablation_financial.cv_roc_auc_with, 3)} → {dec(m.ablation_financial.cv_roc_auc_without, 3)}.
                The timing of these fields in the source data is undocumented, so part of their signal may reflect dropout rather than precede it.</p>
            </Panel>
          )}
        </div>
      </div>

      <Panel title="Data, method and limitations">
        <div className="grid cols-2">
          <dl className="props">
            <dt>Dataset</dt><dd>{m.dataset.name} (DOI {m.dataset.doi}, {m.dataset.license})</dd>
            <dt>Rows</dt><dd>{int(m.dataset.rows_labelled)} with known outcome; {int(m.dataset.rows_enrolled_unlabelled)} still-enrolled excluded</dd>
            <dt>Split</dt><dd>Stratified 80/20, random seed {String(m.protocol.random_state)}; 5-fold CV on the 80%</dd>
            <dt>Imbalance</dt><dd>{String(m.protocol.imbalance_handling)}</dd>
            <dt>Thresholds</dt><dd>High: {String(m.protocol.high_threshold_rule)}; Medium: {String(m.protocol.medium_threshold_rule)}</dd>
            <dt>Inputs</dt><dd>{m.features.length} features</dd>
            <dt>Dataset hash</dt><dd className="subtle" style={{ wordBreak: "break-all" }}>{m.dataset.sha256}</dd>
          </dl>
          <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6 }}>
            <li>Trained on one Portuguese polytechnic (intakes 2008–2019). Retrain on local data before operational use.</li>
            <li>No intake year in the data, so validation is a random split, not past-vs-future. Real-world performance is likely lower.</li>
            <li>The model learns Dropout vs Graduate. Applied to the {int(m.enrolled_population.n)} still-enrolled students, {pct(m.enrolled_population.share_high)} score High: slow-progress students resemble dropouts.</li>
            <li>Gender, nationality, marital status and special-needs status are excluded as inputs; subgroup error rates are reported above.</li>
            <li>Scores rank students for outreach. They are not determinations and must never be used to penalise a student.</li>
          </ul>
        </div>
      </Panel>
    </>
  );
}

function CutoffTable({ rows }: { rows: [string, AtThreshold][] }) {
  return (
    <div className="table-wrap"><table className="data">
      <thead><tr><th>Cut-off</th><th className="r">Threshold</th><th className="r">Precision</th><th className="r">Recall</th><th className="r">F1</th><th className="r">Accuracy</th><th className="r">Flagged</th></tr></thead>
      <tbody>{rows.map(([label, a]) => (
        <tr key={label}><td>{label}</td><td className="r">{pct(a.threshold, 1)}</td><td className="r">{dec(a.precision, 3)}</td><td className="r">{dec(a.recall, 3)}</td>
          <td className="r">{dec(a.f1, 3)}</td><td className="r">{dec(a.accuracy, 3)}</td><td className="r">{pct(a.flagged_share)}</td></tr>))}
      </tbody>
    </table></div>
  );
}

function Confusion({ title, a }: { title: string; a: AtThreshold }) {
  const c = a.confusion_matrix;
  const cell = (n: number, label: string) => <td className="r" style={{ padding: "10px 12px" }}><strong className="num">{n}</strong><div className="subtle">{label}</div></td>;
  return (
    <div>
      <h3 style={{ marginBottom: 6 }}>Confusion matrix: {title}</h3>
      <table className="data">
        <thead><tr><th /><th className="r">Flagged</th><th className="r">Not flagged</th></tr></thead>
        <tbody>
          <tr><th style={{ background: "none" }}>Dropped out</th>{cell(c.tp, "true positive")}{cell(c.fn, "missed")}</tr>
          <tr><th style={{ background: "none" }}>Graduated</th>{cell(c.fp, "false alarm")}{cell(c.tn, "true negative")}</tr>
        </tbody>
      </table>
    </div>
  );
}

function Curve({ title, x, y, data }: { title: string; x: string; y: string; data: { x: number; y: number }[] }) {
  return (
    <Panel title={title}>
      <div style={{ height: 220 }}>
        <ResponsiveContainer>
          <LineChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 14 }}>
            <CartesianGrid stroke={GRID} />
            <XAxis type="number" dataKey="x" domain={[0, 1]} {...axisProps} tickFormatter={(v: number) => dec(v, 1)} label={{ value: x, position: "insideBottom", offset: -8, fill: "#8a93a3", fontSize: 11 }} />
            <YAxis type="number" domain={[0, 1]} {...axisProps} width={36} tickFormatter={(v: number) => dec(v, 1)} />
            <RTooltip content={<Tooltip format={(v) => dec(Number(v), 3)} title={(_, p) => `${x} ${dec(Number(p?.x), 3)}`} />} />
            <Line dataKey="y" name={y} stroke={ACCENT} strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Panel>
  );
}

function Versions() {
  const { can } = useAuth();
  const manage = can("models:manage");
  const models = useModels();
  const jobs = useJobs(manage);
  const qc = useQueryClient();
  const retrain = useMutation({ mutationFn: () => api.post("/api/models/retrain"), onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }) });
  const activate = useMutation({ mutationFn: (v: string) => api.post(`/api/models/${v}/activate`), onSuccess: () => qc.invalidateQueries() });
  return (
    <Panel title="Model versions" flush actions={manage && (
      <button className="btn" disabled={retrain.isPending} onClick={() => retrain.mutate()}>Retrain from dataset</button>
    )}>
      {retrain.isError && <div className="panel-body"><ErrorState error={retrain.error} /></div>}
      {activate.isError && <div className="panel-body"><ErrorState error={activate.error} /></div>}
      {manage && jobs.data && jobs.data.length > 0 && (
        <div className="panel-body" style={{ borderBottom: "1px solid var(--border)" }}>
          <div className="subtle" style={{ marginBottom: 4 }}>Recent training jobs</div>
          {jobs.data.slice(0, 3).map((j) => (
            <div key={j.id} className="row" style={{ fontSize: 13 }}>
              <span className="tag">{j.status}</span><span>{dateTime(j.created_at)} by {j.created_by}</span>
              {j.versions.length > 0 && <span className="subtle">→ {j.versions.join(", ")}</span>}
              {j.error && <span style={{ color: "var(--danger)" }}>{j.error}</span>}
            </div>
          ))}
          <div className="subtle" style={{ marginTop: 4 }}>New versions are registered but not activated. Compare metrics before activating.</div>
        </div>
      )}
      <QueryState q={models}>
        {(rows) => (
          <div className="table-wrap"><table className="data">
            <thead><tr><th>Version</th><th>Stage</th><th>Model</th><th>Trained</th><th className="r">ROC-AUC</th><th className="r">PR-AUC</th><th>Status</th>{manage && <th />}</tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.version}>
                <td className="num">{r.version}</td><td>{STAGE_LABEL[r.stage]}</td><td>{MODEL_LABEL[r.model_type]}</td><td>{dateTime(r.created_at)}</td>
                <td className="r">{dec(r.test_roc_auc, 3)}</td><td className="r">{dec(r.test_pr_auc, 3)}</td>
                <td>{r.is_active ? <span className="tag" style={{ color: "var(--ok)" }}>Active</span> : <span className="tag">Inactive</span>}</td>
                {manage && <td>{!r.is_active && <button className="btn small" disabled={activate.isPending}
                  onClick={() => { if (confirm(`Activate ${r.version}? Thresholds configured for the previous version will reset to this model's defaults.`)) activate.mutate(r.version); }}>Activate</button>}</td>}
              </tr>))}
            </tbody>
          </table></div>
        )}
      </QueryState>
    </Panel>
  );
}
