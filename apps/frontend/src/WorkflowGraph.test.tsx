import { render, fireEvent, within } from '@testing-library/react'
import { expect, test } from 'vitest'
import { WorkflowGraph } from './WorkflowGraph'

test('only active processing animates and stage evidence follows the selected run', () => {
  const run = { id: 'selected', status: 'RUNNING', current_stage: 'TRIAGE' }
  const step = {
    id: 's',
    attempt_number: 1,
    agent_name: 'TRIAGE_AGENT',
    step_key: 'triage-v1',
    duration_ms: 50,
    status: 'RUNNING',
  }
  const props = {
    run,
    ticket: null,
    steps: [step],
    gates: [
      {
        id: 'another',
        investigation_run_id: 'other',
        evaluation_type: 'PRE_REPAIR',
        decision: 'PASSED',
        status: 'COMPLETED',
      },
    ],
    repairs: [],
  }
  const view = render(<WorkflowGraph {...props} />)
  const graph = within(view.container)
  expect(view.container.querySelectorAll('.flowing .edge')).toHaveLength(1)
  expect(graph.queryByText('PASSED')).toBeNull()
  fireEvent.click(graph.getByRole('button', { name: /Triage/ }))
  expect(graph.getByText(/Attempt 1 · RUNNING/)).toBeTruthy()
  view.rerender(
    <WorkflowGraph
      {...props}
      run={{ ...run, status: 'COMPLETED', current_stage: 'FINISHED' }}
      steps={[{ ...step, status: 'COMPLETED' }]}
    />,
  )
  expect(view.container.querySelector('.flowing')).toBeNull()
  expect(graph.getByText(/Attempt 1 · COMPLETED/)).toBeTruthy()
})
test('an empty workflow has connected nodes without execution claims', () => {
  const { container } = render(
    <WorkflowGraph ticket={null} steps={[]} gates={[]} repairs={[]} />,
  )
  expect(container.querySelectorAll('.edge')).toHaveLength(10)
  expect(container.querySelector('.flowing')).toBeNull()
  expect(within(container).getAllByText('No record')).toHaveLength(11)
})
