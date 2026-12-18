const base = import.meta.env.VITE_MINIERP_API_BASE_URL || 'http://127.0.0.1:8001'

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = localStorage.getItem('minierp_token')
  const response = await fetch(`${base}${path}`, { ...options, headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...options.headers } })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(payload?.error?.message || payload?.detail?.message || payload?.detail || 'Request failed')
  return payload as T
}

export type Actor = { id: string; email: string; full_name: string; role: 'STAFF' | 'MANAGER'; tenant_code: string; tenant_name: string }
export type Product = { id: string; sku: string; name: string; unit_price_minor: number; tenant_id: string }
export type Inventory = { id: string; product_id: string; quantity_available: number }
export type Order = { id: string; order_number: string; status: string; is_backorder: boolean; items: { product_id: string; quantity: number; unit_price_minor: number }[] }
export type Invoice = { id: string; invoice_number: string; order_id: string; total_minor: number; actual_total_minor: number }
