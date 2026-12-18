import { afterEach, describe, expect, it, vi } from 'vitest'
import { request } from './api'

afterEach(() => { vi.restoreAllMocks(); localStorage.clear() })

describe('MiniERP API client', () => {
  it('adds the session token and returns the API payload', async () => {
    localStorage.setItem('minierp_token', 'synthetic-session')
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ success: true, data: { ok: true } }), { status: 200 }))
    await expect(request('/api/v1/health')).resolves.toEqual({ success: true, data: { ok: true } })
    expect(fetchMock.mock.calls[0][1]?.headers).toMatchObject({ Authorization: 'Bearer synthetic-session' })
  })

  it('surfaces the server business error', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ detail: { message: 'Insufficient inventory' } }), { status: 400 }))
    await expect(request('/api/v1/orders', { method: 'POST' })).rejects.toThrow('Insufficient inventory')
  })
})
