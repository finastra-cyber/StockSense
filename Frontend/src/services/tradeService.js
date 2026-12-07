/**
 * Trade service — bridges Zustand store (mock) and real backend.
 * POST /api/trade/order
 * GET  /api/portfolio
 * GET  /api/transactions
 * POST /api/account/reset
 */
import api from './api.js'

const USE_MOCKS = import.meta.env.VITE_USE_MOCKS !== 'false'

/**
 * Place a paper trade order (real backend mode only).
 * In mock mode the Zustand tradeStore handles everything client-side.
 */
export async function placeOrder({ symbol, side, quantity }) {
  if (USE_MOCKS) {
    throw new Error('Use tradeStore.buy/sell in mock mode')
  }
  const res = await api.post('/api/trade/order', { symbol, side, quantity, order_type: 'MARKET' })
  return res.data
}

export async function fetchPortfolio() {
  if (USE_MOCKS) return null
  const res = await api.get('/api/portfolio')
  return res.data
}

export async function fetchTransactions({ page = 1, limit = 20, side, symbol } = {}) {
  if (USE_MOCKS) return null
  const params = { page, limit }
  if (side)   params.side   = side
  if (symbol) params.symbol = symbol
  const res = await api.get('/api/transactions', { params })
  return res.data
}

export async function resetAccount() {
  if (USE_MOCKS) return null
  const res = await api.post('/api/account/reset', { confirm: true })
  return res.data
}

export async function estimateOrder({ symbol, side, quantity }) {
  if (USE_MOCKS) return null
  const res = await api.post('/api/trade/estimate', { symbol, side, quantity })
  return res.data
}

export async function fetchPortfolioPerformance(range = '3M') {
  if (USE_MOCKS) return null
  const res = await api.get('/api/portfolio/performance', { params: { range } })
  return res.data
}

export async function fetchWatchlist() {
  if (USE_MOCKS) return null
  const res = await api.get('/api/watchlist')
  return res.data
}

export async function addToWatchlist(symbol) {
  if (USE_MOCKS) return null
  const res = await api.post('/api/watchlist', { symbol })
  return res.data
}

export async function removeFromWatchlist(symbol) {
  if (USE_MOCKS) return null
  await api.delete(`/api/watchlist/${symbol}`)
}
