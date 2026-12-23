const base = import.meta.env.VITE_MINIERP_API_BASE_URL || 'http://127.0.0.1:8001'

const endpoints = ['health', 'auth/login', 'dashboard/summary', 'products', 'inventory',
  'orders', 'invoices', 'policies', 'support/tickets'].map(route => '/api/v1/' + route)

function endpoint(path: string): URL {
  const fixed = endpoints.find(route => route === path)
  if (fixed) return new URL(fixed, base)
  const search = '/api/v1/products?search='
  if (path.startsWith(search)) {
    const url = new URL('/api/v1/products', base)
    url.searchParams.set('search', decodeURIComponent(path.slice(search.length)))
    return url
  }
  const match = /^\/api\/v1\/inventory\/([a-f0-9-]{36})\/adjust$/i.exec(path)
  if (match) return new URL('/api/v1/inventory/' + encodeURIComponent(match[1]) + '/adjust', base)
  const invoiceMatch = /^\/api\/v1\/orders\/([a-f0-9-]{36})\/invoice$/i.exec(path)
  if (invoiceMatch) return new URL('/api/v1/orders/' + encodeURIComponent(invoiceMatch[1]) + '/invoice', base)
  throw new Error('Unsupported MiniERP endpoint')
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = localStorage.getItem('minierp_token')
  const response = await fetch(endpoint(path), { ...options, redirect: 'error', headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers } })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(payload?.error?.message || payload?.detail?.message || payload?.detail || 'Request failed')
  return payload as T
}

export type Actor = { id: string; email: string; full_name: string; role: 'STAFF' | 'MANAGER'; tenant_code: string; tenant_name: string }
export type Product = { id: string; sku: string; name: string; unit_price_minor: number; tenant_id: string }
export type Inventory = { id: string; product_id: string; quantity_available: number }
export type Order = { id: string; order_number: string; status: string; is_backorder: boolean; items: { product_id: string; quantity: number; unit_price_minor: number }[] }
export type Invoice = { id: string; invoice_number: string; order_id: string; total_minor: number; actual_total_minor: number }
