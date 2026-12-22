/// <reference types="@testing-library/jest-dom" />
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import App from './App'

beforeEach(() => {
  localStorage.clear()
  vi.restoreAllMocks()
})

test('shows authenticated login and keeps the backend token in memory', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url.endsWith('/auth/login')) return new Response(JSON.stringify({ data: { access_token: 'test-token' } }), { status: 200 })
    return new Response(JSON.stringify({ data: [] }), { status: 200 })
  }))
  render(<App />)
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'admin@example.com' } })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secure-password' } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  await waitFor(() => expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/auth/me'),
    expect.objectContaining({ headers: expect.objectContaining({ Authorization: 'Bearer test-token' }) })))
  expect(localStorage.getItem('promisegate_token')).toBeNull()
  expect(localStorage.getItem('promisegate_refresh_token')).toBeNull()
})

test('renders explicit empty persisted-data state after authentication', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url.endsWith('/auth/login')) return new Response(JSON.stringify({ data: { access_token: 'test-token' } }), { status: 200 })
    return new Response(JSON.stringify({ data: [] }), { status: 200 })
  }))
  render(<App />)
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'admin@example.com' } })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secure-password' } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  expect(await screen.findByText('No persisted agent runs are available yet.')).toBeTruthy()
})
