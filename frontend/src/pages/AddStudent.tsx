import { useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useDepartments, useReference } from "../api/hooks";
import type { StudentDetail } from "../api/types";
import { PageHeader } from "../components/Layout";
import { FieldErrors, Panel, QueryState } from "../components/ui";

const thisYear = new Date().getFullYear();

const initial = {
  student_number: "", first_name: "", last_name: "", department_code: "", intake_year: String(thisYear), current_semester: "1",
  admission_grade: "", previous_qualification_grade: "", age_at_enrollment: "", application_order: "0",
  application_mode: "", previous_qualification: "", mother_qualification: "", father_qualification: "",
  daytime_attendance: true, displaced: false, scholarship_holder: false,
  tuition_fees_up_to_date: "", debtor: "",
};
type Form = typeof initial;

const tri = (v: string) => (v === "" ? null : v === "yes");

export default function AddStudent() {
  const ref = useReference();
  const depts = useDepartments();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [f, setF] = useState<Form>(initial);
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setF((s) => ({ ...s, [k]: v }));

  const create = useMutation({
    mutationFn: () => api.post<StudentDetail>("/api/students", {
      student_number: f.student_number.trim(), first_name: f.first_name.trim(), last_name: f.last_name.trim(),
      department_code: f.department_code, intake_year: Number(f.intake_year), current_semester: Number(f.current_semester),
      enrolment: {
        admission_grade: Number(f.admission_grade), previous_qualification_grade: Number(f.previous_qualification_grade),
        age_at_enrollment: Number(f.age_at_enrollment), application_order: Number(f.application_order),
        application_mode: Number(f.application_mode), previous_qualification: Number(f.previous_qualification),
        mother_qualification: Number(f.mother_qualification), father_qualification: Number(f.father_qualification),
        daytime_attendance: f.daytime_attendance, displaced: f.displaced, scholarship_holder: f.scholarship_holder,
      },
      financial: { tuition_fees_up_to_date: tri(f.tuition_fees_up_to_date), debtor: tri(f.debtor) },
    }),
    onSuccess: (s) => { qc.invalidateQueries(); nav(`/prediction/${s.id}`); },
  });

  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate(); };

  return (
    <>
      <PageHeader title="Add student" crumb="Student Directory">
        Record only what is needed for risk assessment. Fields marked as model inputs are used by the enrolment-stage model.
      </PageHeader>
      <div className="page">
        <QueryState q={ref}>
          {(r) => (
            <form onSubmit={submit} className="stack" style={{ gap: 16 }}>
              <div className="grid cols-2">
                <Panel title="Identity and programme">
                  <Grid>
                    <Field label="Student number"><input required pattern="[A-Za-z0-9\-]{3,32}" value={f.student_number} onChange={(e) => set("student_number", e.target.value)} /></Field>
                    <Field label="Department">
                      <select required value={f.department_code} onChange={(e) => set("department_code", e.target.value)}>
                        <option value="">Select…</option>{depts.data?.map((d) => <option key={d.code} value={d.code}>{d.name}</option>)}
                      </select>
                    </Field>
                    <Field label="First name"><input required maxLength={80} value={f.first_name} onChange={(e) => set("first_name", e.target.value)} /></Field>
                    <Field label="Last name"><input required maxLength={80} value={f.last_name} onChange={(e) => set("last_name", e.target.value)} /></Field>
                    <Field label="Intake year"><input type="number" required min={1990} max={2100} value={f.intake_year} onChange={(e) => set("intake_year", e.target.value)} /></Field>
                    <Field label="Current semester"><input type="number" required min={1} max={12} value={f.current_semester} onChange={(e) => set("current_semester", e.target.value)} /></Field>
                  </Grid>
                </Panel>
                <Panel title="Financial status (optional)" description="Used only by the semester-1 model. Leave as “Not recorded” if unknown.">
                  <Grid>
                    <Field label="Tuition fees up to date"><YesNo value={f.tuition_fees_up_to_date} onChange={(v) => set("tuition_fees_up_to_date", v)} /></Field>
                    <Field label="Outstanding debt"><YesNo value={f.debtor} onChange={(v) => set("debtor", v)} /></Field>
                  </Grid>
                </Panel>
              </div>
              <Panel title="Enrolment information (model inputs)">
                <Grid cols={3}>
                  <Field label="Admission grade (0–200)"><input type="number" required min={0} max={200} step={0.1} value={f.admission_grade} onChange={(e) => set("admission_grade", e.target.value)} /></Field>
                  <Field label="Previous qualification grade (0–200)"><input type="number" required min={0} max={200} step={0.1} value={f.previous_qualification_grade} onChange={(e) => set("previous_qualification_grade", e.target.value)} /></Field>
                  <Field label="Age at enrolment"><input type="number" required min={15} max={80} value={f.age_at_enrollment} onChange={(e) => set("age_at_enrollment", e.target.value)} /></Field>
                  <Field label="Application preference (0 = first choice)"><input type="number" required min={0} max={9} value={f.application_order} onChange={(e) => set("application_order", e.target.value)} /></Field>
                  <Field label="Application mode"><Codes required value={f.application_mode} onChange={(v) => set("application_mode", v)} options={r.application_modes} /></Field>
                  <Field label="Previous qualification"><Codes required value={f.previous_qualification} onChange={(v) => set("previous_qualification", v)} options={r.previous_qualifications} /></Field>
                  <Field label="Mother's highest qualification"><Codes required value={f.mother_qualification} onChange={(v) => set("mother_qualification", v)} options={r.parent_qualifications} /></Field>
                  <Field label="Father's highest qualification"><Codes required value={f.father_qualification} onChange={(v) => set("father_qualification", v)} options={r.parent_qualifications} /></Field>
                </Grid>
                <div className="row" style={{ marginTop: 14, gap: 20 }}>
                  <Check label="Daytime attendance" checked={f.daytime_attendance} onChange={(v) => set("daytime_attendance", v)} />
                  <Check label="Living away from family home" checked={f.displaced} onChange={(v) => set("displaced", v)} />
                  <Check label="Scholarship holder" checked={f.scholarship_holder} onChange={(v) => set("scholarship_holder", v)} />
                </div>
              </Panel>
              <FieldErrors error={create.error} />
              <div className="row">
                <button className="btn primary" disabled={create.isPending}>{create.isPending ? "Saving…" : "Create student"}</button>
                <Link className="btn" to="/students">Cancel</Link>
              </div>
            </form>
          )}
        </QueryState>
      </div>
    </>
  );
}

function Grid({ children, cols = 2 }: { children: ReactNode; cols?: number }) {
  return <div className={`grid cols-${cols}`} style={{ gap: 12 }}>{children}</div>;
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="field">{label}{children}</label>;
}

function Codes({ value, onChange, options, required }: { value: string; onChange: (v: string) => void; options: { code: number; label: string }[]; required?: boolean }) {
  return (
    <select required={required} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">Select…</option>
      {options.map((o) => <option key={o.code} value={o.code}>{o.label}</option>)}
    </select>
  );
}

function YesNo({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">Not recorded</option><option value="yes">Yes</option><option value="no">No</option>
    </select>
  );
}

function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return <label className="row" style={{ gap: 6, fontSize: 13 }}><input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />{label}</label>;
}
