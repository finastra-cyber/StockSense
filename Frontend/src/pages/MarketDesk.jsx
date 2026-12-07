import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Moon, Sun, TrendingUp } from 'lucide-react'
import { ResponsiveContainer, LineChart, Line, Tooltip, YAxis, XAxis } from 'recharts'
import api from '../services/api.js'
import { formatINR } from '../utils/formatters.js'
import { useAuth } from '../context/AuthContext.jsx'
import { useThemeStore } from '../store/themeStore.js'
import { useDocTitle } from '../hooks/useDocTitle.js'
import './MarketDesk.css'

const USD = new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'})

function useResource(path, revision) {
  const [state, setState] = useState({})
  useEffect(() => {
    const controller = new AbortController()
    api.get(path, { signal: controller.signal, timeout: 60000 })
      .then(({ data }) => setState({ path, revision, data }))
      .catch(error => {
        if (!controller.signal.aborted) setState({ path, revision, error: error.response?.data?.detail || 'Request unavailable. Retry to refresh.' })
      })
    return () => controller.abort()
  }, [path, revision])
  return state.path === path && state.revision === revision ? state : {}
}

function Result({ resource, children }) {
  if (resource.error) return <p role="status">{resource.error}</p>
  return resource.data == null ? <p>Loadingâ€¦</p> : children(resource.data)
}

export default function MarketDesk() {
  useDocTitle('Market account')
  const { theme, toggle } = useThemeStore()
  const { logout } = useAuth()
  const [symbol, select] = useState('RELIANCE')
  const [input, setInput] = useState(symbol)
  const [qty, setQty] = useState('1')
  const [revision, refresh] = useState(0)
  const [busy, setBusy] = useState(false)
  const [message, notify] = useState('')
  const stock = encodeURIComponent(symbol)
  const portfolio = useResource('/api/portfolio', revision)
  const performance = useResource('/api/portfolio/performance', revision)
  const history = useResource('/api/transactions', revision)
  const watch = useResource('/api/watchlist', revision)
  const catalog = useResource('/api/markets/catalog', 0)
  const quote = useResource('/api/stocks/'+stock, revision)
  const candles = useResource('/api/stocks/'+stock+'/history?tf=3M', revision)
  const news = useResource('/api/news/'+stock, revision)
  const model = useResource('/api/ai/historical/'+stock, revision)
  async function mutate(path, body, success, method='post') {
    setBusy(true)
    notify('')
    try {
      const { data } = await api.request({ url:path, method, data:body, timeout:60000 })
      notify(data?.message || success)
      refresh(n=>n+1)
    } catch (error) {
      notify(error.response?.data?.detail || 'Response unavailable. Refresh your transactions before retrying.')
    } finally { setBusy(false) }
  }
  const order = side => mutate('/api/trade/order',{symbol,side,quantity:Number(qty),order_type:'MARKET'},'Order recorded.')
  const disabled = busy || !quote.data?.tradable || !quote.data?.price || quote.data.stale || !Number.isInteger(Number(qty)) || Number(qty)<1 || Number(qty)>10000
  function choose(value) { select(value); setInput(value); notify('') }
  const pct = n => (n*100).toFixed(1)+'%'
  return <main className="market-desk">
    <header><Link to="/" className="desk-brand"><span><TrendingUp size={18} aria-hidden="true"/></span>FinAstra</Link><Link to="/app/practice">Practice with simulated prices</Link><button onClick={toggle} aria-label="Toggle theme">{theme==='dark'?<Sun size={16}/>:<Moon size={16}/>}</button><button onClick={logout}>Log out</button></header>
    <h1>Paper trading account</h1>
    <Result resource={portfolio}>{p=><div className="desk-stats"><div>Virtual cash<strong>{formatINR(p.cash)}</strong></div><div>Portfolio value<strong>{formatINR(p.total_value)}</strong></div><div>Holdings P&amp;L<strong>{formatINR(p.pnl)}</strong></div></div>}</Result>
    <form onSubmit={e=>{e.preventDefault(); if(input.trim()) choose(input.trim().toUpperCase())}}>
      <label>Stock symbol<input required list="stock-catalog" value={input} onChange={e=>setInput(e.target.value)} placeholder="e.g. TCS"/><datalist id="stock-catalog">{catalog.data?.map(s=><option key={s.symbol} value={s.symbol}>{s.name}</option>)}</datalist></label><button>Look up stock</button><button type="button" onClick={()=>refresh(v=>v+1)}>Refresh</button>
    </form>
    <div className="desk-grid"><section><h2>{symbol}</h2>
      <Result resource={quote}>{q=><p>{q.name} Â· {q.exchange === 'NASDAQ' ? USD.format(q.price) : formatINR(q.price)}<br/>{q.stale?'Cached quote':(q.provider || 'Market provider')+' daily price'} {q.asOf?.slice(0,10)}</p>}</Result>
      <label>Shares<input type="number" min="1" max="10000" step="1" value={qty} onChange={e=>setQty(e.target.value)}/></label>
      <button className="desk-buy" disabled={disabled} onClick={()=>order('BUY')}>Paper buy</button><button className="desk-sell" disabled={disabled} onClick={()=>order('SELL')}>Paper sell</button>
      <button disabled={busy || !quote.data} onClick={()=>mutate('/api/watchlist',{symbol},'Added to watchlist.')}>Watch stock</button>
    </section><section><h2>Historical model</h2><Result resource={model}>{m=><><strong>{m.signal}</strong><p>{m.observations} market observations through {new Date(m.through*1000).toLocaleDateString()}</p><p>Neighbour votes Â· BUY {pct(m.probabilities.BUY)} Â· HOLD {pct(m.probabilities.HOLD)} Â· SELL {pct(m.probabilities.SELL)}</p>
      <p>{m.finbert_articles ? m.finbert_articles+" scored headlines available" : "Price and volume only. No scored headlines available."}</p>
      {m.vader_baseline && <p>VADER comparison Â· Macro F1 {m.vader_baseline.macro_f1.toFixed(2)}</p>}
      <p>{m.evaluated} walk-forward predictions Â· Accuracy {pct(m.accuracy)} Â· Macro F1 {m.macro_f1.toFixed(2)}</p><p>Strategy {pct(m.strategy_return)} Â· Buy and hold {pct(m.benchmark_return)} Â· Max drawdown {pct(m.max_drawdown)}</p></>}</Result></section></div>
    <section><h2>{symbol} ? daily closes</h2><Result resource={candles}>{rows=>rows.length?
      <ResponsiveContainer width="100%" height={200}><LineChart data={rows}><XAxis dataKey="time" tickFormatter={t=>new Date(t*1000).toLocaleDateString()} minTickGap={50}/><YAxis domain={['auto','auto']}/><Tooltip labelFormatter={t=>new Date(t*1000).toLocaleDateString()}/><Line dataKey="close" stroke="#818cf8" dot={false}/></LineChart></ResponsiveContainer>:'Historical prices unavailable.'}</Result></section>
    {message && <p role="status">{message}</p>}
    <section><h2>Account performance</h2><Result resource={performance}>{p=><><p>Total return {p.total_return}% · Recorded drawdown {p.max_drawdown}%</p>
      {p.equity_curve.length>1 && <ResponsiveContainer width="100%" height={160}><LineChart data={p.equity_curve}><XAxis dataKey="date"/><YAxis domain={['auto','auto']}/><Tooltip/><Line dataKey="value" stroke="#10b981"/></LineChart></ResponsiveContainer>}</>}</Result></section>
    <section><h2>Holdings</h2><Result resource={portfolio}>{p=>p.holdings.length?p.holdings.map(h=><p key={h.symbol}>{h.symbol} Â· {h.qty} shares Â· Average {formatINR(h.avgPrice)} ? Value {formatINR(h.value)} ({h.valuation_source})</p>):'Your first purchase will appear here.'}</Result></section>
    <section><h2>Recent transactions</h2><a href="/api/transactions/export">Download CSV</a><Result resource={history}>{rows=>rows.length?rows.map(t=><p key={t.id}>{t.side} {t.qty} {t.symbol} Â· {formatINR(t.price)} per share Â· Total {formatINR(t.value)}</p>):'No orders yet.'}</Result></section>
    <section><h2>Watchlist</h2><Result resource={watch}>{rows=>rows.length?rows.map(w=><div key={w.symbol}><button onClick={()=>choose(w.symbol)}>{w.symbol}</button><button disabled={busy} onClick={()=>mutate('/api/watchlist/'+encodeURIComponent(w.symbol),undefined,'Removed.','delete')}>Remove</button></div>):'No saved stocks.'}</Result></section>
    <section><h2>{symbol} news</h2><button disabled={busy} onClick={()=>mutate('/api/news/refresh/'+stock,{},'News updated.')}>Refresh news</button><Result resource={news}>{rows=>rows.length?rows.map(n=><p key={n.id}><a href={/^https?:\/\//i.test(n.url)?n.url:undefined} target="_blank" rel="noreferrer">{n.headline}</a> Â· {n.source} ? {n.sentiment_available ? n.label+' ('+n.score+')' : 'Sentiment unavailable'}</p>):'No articles available.'}</Result></section>
  </main>
}
