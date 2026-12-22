import { useState } from 'react'
import {
  Ticket,
  Layers,
  ListFilter,
  Search,
  ScanLine,
  ShieldCheck,
  CodeXml,
  FlaskConical,
  Radar,
  GitPullRequest,
  ChevronDown,
  type LucideIcon,
} from 'lucide-react'

export type Issue = {
  id: string
  title: string
  ticket_number?: string
  status: string
  priority?: string
  description?: string
  created_at?: string
}
export type Run = {
  id: string
  current_stage?: string
  status: string
  created_at?: string
  input_snapshot?: { ticket?: Issue; project?: { name?: string }; requirements?: { id: string; requirement_key: string; version: number }[] }
  result?: { outcome?: string; limitation?: string; triage?: { relevant_requirement_ids?: string[] }; verification?: { decision_summary?: string } }
  recovery_count?: number
  started_at?: string
  finished_at?: string
  error_code?: string
}
export type Step = {
  id: string
  step_key: string
  agent_name: string
  status: string
  attempt_number: number
  duration_ms: number
  output_summary?: { summary?: string; decision_summary?: string; error?: string }
}
export type Repair = {
  id: string
  investigation_run_id: string
  status: string
  pre_repair_gate_id: string
  post_repair_gate_id?: string
  final_outcome?: string
  candidate_revision?: string
  workspace_reference?: string
  candidate_source_tree_hash?: string
}
export type Gate = {
  id: string
  investigation_run_id: string
  evaluation_type: string
  decision?: string
  status: string
}
type Stage = {
  label: string
  icon: LucideIcon
  caption: string
  state?: string
  detail?: string
  moving?: boolean
}
const agents = [
  ['CONTEXT_LOADING', 'context', 'Load context', Layers, 'System'],
  ['TRIAGE', 'triage', 'Triage', ListFilter, 'Classification'],
  [
    'INVESTIGATION',
    'investigate',
    'Investigation',
    Search,
    'Defect reproduction',
  ],
  ['VERIFICATION', 'verify', 'Verification', ScanLine, 'Independent checks'],
] as const

export function WorkflowGraph({
  run,
  ticket,
  steps,
  repairs,
  gates,
}: {
  run?: Run
  ticket: Issue | null
  steps: Step[]
  repairs: Repair[]
  gates: Gate[]
}) {
  const [expanded, expand] = useState('')
  const issue = ticket ?? run?.input_snapshot?.ticket
  const repair = run && repairs.find((r) => r.investigation_run_id === run.id)
  function gate(type: string, id?: string): Stage {
    const record =
      run &&
      gates.find(
        (g) =>
          g.investigation_run_id === run.id &&
          g.evaluation_type === type &&
          (!id || g.id === id),
      )
    return {
      label: type === 'PRE_REPAIR' ? 'Pre-repair gate' : 'Post-repair gate',
      caption: 'Customer Promise Gate',
      icon: ShieldCheck,
      state: record?.decision ?? record?.status,
      detail: record?.id,
    }
  }
  const stages: Stage[] = [
    {
      label: 'Customer ticket',
      caption: issue?.ticket_number ?? 'Input',
      icon: Ticket,
      state: issue?.status,
      detail: issue?.title,
    },
    ...agents.map(([key, prefix, label, icon, caption]) => {
      const attempts = steps.filter((s) => s.step_key.split('-')[0] === prefix)
      const step = attempts.at(-1)
      const current = run?.current_stage === key
      const moving =
        current &&
        run?.status === 'RUNNING' &&
        (!step || step.status === 'RUNNING')
      return {
        label,
        icon,
        caption: step?.agent_name.replaceAll('_', ' ') ?? caption,
        state: step?.status ?? (current ? run?.status : undefined),
        moving,
        detail:
          attempts
            .map(
              (a) =>
                'Attempt ' +
                a.attempt_number +
                ' · ' +
                a.status +
                ' · ' +
                a.duration_ms +
                ' ms ' + (a.output_summary?.summary ?? a.output_summary?.decision_summary ?? a.output_summary?.error ?? ''),
            )
            .join(' / ') || (current ? run?.id : undefined),
      }
    }),
    gate('PRE_REPAIR', repair?.pre_repair_gate_id),
    {
      label: 'Tirion',
      caption: 'Repair worker',
      icon: CodeXml,
      state: repair?.status,
      detail: repair?.candidate_revision ?? repair?.id,
      moving: repair?.status === 'REPAIRING',
    },
    {
      label: 'Candidate tests',
      caption: 'Test suite',
      icon: FlaskConical,
      state: repair?.status === 'TESTING' ? 'TESTING' : undefined,
      moving: repair?.status === 'TESTING',
    },
    {
      label: 'SonarQube',
      caption: 'Quality gate',
      icon: Radar,
      state: repair?.status === 'QUALITY_CHECK' ? 'QUALITY_CHECK' : undefined,
      moving: repair?.status === 'QUALITY_CHECK',
    },
    gate('POST_REPAIR', repair?.post_repair_gate_id),
    {
      label: 'GitHub PR',
      caption: 'Human review',
      icon: GitPullRequest,
      state: repair?.final_outcome === 'PR_CREATED' ? 'PR_CREATED' : undefined,
      detail:
        repair?.final_outcome === 'PR_CREATED'
          ? repair.workspace_reference
          : undefined,
    },
  ]
  return (
    <>
      <div className="run-meta">
        {run ? (
          <>
            <strong>Run {run.id.slice(0, 8)}</strong>
            <span>{run.current_stage?.replaceAll('_', ' ')}</span>
            <span className={'status ' + run.status.toLowerCase()}>
              {run.status}
            </span>
            {run.error_code}
            <span>{run.input_snapshot?.project?.name}</span>
            <span>{run.result?.outcome?.replaceAll('_', ' ')}</span>
            {run.recovery_count !== undefined && <span>Recoveries {run.recovery_count}</span>}
          </>
        ) : (
          <span>Workflow map · No run selected</span>
        )}
      </div>
      {run && <details>
        <summary>Run details and requirements</summary>
        <p>{run.id}</p>
        <p>{run.started_at} {run.finished_at && ' to ' + run.finished_at}</p>
        <p>{run.result?.limitation ?? run.result?.verification?.decision_summary}</p>
        {run.input_snapshot?.requirements?.filter(r => run.result?.triage?.relevant_requirement_ids?.includes(r.id))
          .map(r => <p key={r.id}>{r.requirement_key} · version {r.version}</p>)}
      </details>}
      <ol className="canvas">
        {stages.map(
          ({ label, icon: Icon, state, detail, caption, moving }, i) => (
            <li key={label} className={moving ? 'flowing' : ''}>
              {i > 0 && (
                <svg className="edge" width="18" height="42" aria-hidden="true">
                  <path d="M9 0V38" />
                  <polygon points="4,33 14,33 9,41" />
                </svg>
              )}
              <button
                type="button"
                className="node"
                aria-expanded={expanded === label}
                onClick={() => expand(expanded === label ? '' : label)}
              >
                <span className="tile">
                  <Icon size={19} />
                </span>
                <span>
                  <strong>{label}</strong>
                  <small>{caption}</small>
                </span>
                <span className={'status ' + state?.toLowerCase()}>
                  {state?.replaceAll('_', ' ') ?? 'No record'}
                </span>
                <ChevronDown size={14} />
                {expanded === label && (
                  <span className="evidence">
                    {detail ||
                      (state
                        ? 'Recorded status · ' + state
                        : 'No evidence returned for this stage.')}
                  </span>
                )}
              </button>
            </li>
          ),
        )}
      </ol>
    </>
  )
}
