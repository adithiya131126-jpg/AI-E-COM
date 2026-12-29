import { useEffect, useState } from 'react'
import { signInAdmin } from './adminAuth.js'
import { adminHeaders, discoverAdminAccess, LOCAL_ADMIN_ACCESS } from './adminApi.js'
import { sendManualRecipientTestEmail } from './manualTestEmail.js'

const apiUrl = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')
const money = (value) => `₹${Number(value || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`

function SummaryCard({ label, value, detail }) {
  return <article className="summary-card"><p>{label}</p><strong>{value}</strong><small>{detail}</small></article>
}

export default function AdminDashboard() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [accessToken, setAccessToken] = useState('')
  const [authEmail, setAuthEmail] = useState('')
  const [authPassword, setAuthPassword] = useState('')
  const [authError, setAuthError] = useState('')
  const [authLoading, setAuthLoading] = useState(false)
  const [adminIdentity, setAdminIdentity] = useState(null)
  const [campaignData, setCampaignData] = useState(null)
  const [recommendationMetrics, setRecommendationMetrics] = useState(null)
  const [lowStockProducts, setLowStockProducts] = useState([])
  const [stockDrafts, setStockDrafts] = useState({})
  const [adminOrders, setAdminOrders] = useState([])
  const [orderStatusDrafts, setOrderStatusDrafts] = useState({})
  const [managementError, setManagementError] = useState('')
  const [campaignError, setCampaignError] = useState('')
  const [campaignLoading, setCampaignLoading] = useState(true)
  const [runningCampaign, setRunningCampaign] = useState('')
  const [campaignResults, setCampaignResults] = useState({})
  const [sendingTestEmail, setSendingTestEmail] = useState(false)
  const [testEmailResult, setTestEmailResult] = useState(null)
  const [manualRecipient, setManualRecipient] = useState('')
  const [sendingManualEmail, setSendingManualEmail] = useState(false)
  const [manualEmailResult, setManualEmailResult] = useState(null)
  const [manualEmailError, setManualEmailError] = useState('')

  useEffect(() => {
    let active = true
    discoverAdminAccess({ apiUrl })
      .then((access) => { if (active && access) setAccessToken(access) })
      .catch(() => { if (active) setError('Backend is not reachable. Start the backend and refresh this page.') })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!accessToken) return
    fetch(`${apiUrl}/api/admin/summary`, { headers: adminHeaders(accessToken) })
      .then((response) => {
        if (!response.ok) throw new Error('Dashboard data could not be loaded.')
        return response.json()
      })
      .then(setData)
      .catch(() => setError('Could not connect to the dashboard API. Start the backend and refresh.'))
  }, [accessToken])

  useEffect(() => {
    if (!accessToken) return
    fetch(`${apiUrl}/api/admin/orders`, { headers: adminHeaders(accessToken) })
      .then((response) => {
        if (!response.ok) throw new Error('Orders could not be loaded.')
        return response.json()
      })
      .then(setAdminOrders)
      .catch(() => setAdminOrders([]))
  }, [accessToken])

  useEffect(() => {
    if (!accessToken) return
    fetch(`${apiUrl}/api/admin/inventory/low-stock`, { headers: adminHeaders(accessToken) })
      .then((response) => {
        if (!response.ok) throw new Error('Inventory report could not be loaded.')
        return response.json()
      })
      .then(setLowStockProducts)
      .catch(() => setLowStockProducts([]))
  }, [accessToken])

  useEffect(() => {
    if (!accessToken) return
    fetch(`${apiUrl}/api/admin/recommendations/evaluation`, { headers: adminHeaders(accessToken) })
      .then((response) => {
        if (!response.ok) throw new Error('Recommendation evaluation could not be loaded.')
        return response.json()
      })
      .then(setRecommendationMetrics)
      .catch(() => setRecommendationMetrics(null))
  }, [accessToken])

  useEffect(() => {
    if (!accessToken) return
    fetch(`${apiUrl}/api/admin/campaigns`, { headers: adminHeaders(accessToken) })
      .then((response) => {
        if (!response.ok) throw new Error('Campaign settings could not be loaded.')
        return response.json()
      })
      .then(setCampaignData)
      .catch(() => setCampaignError('Could not load email campaign status.'))
      .finally(() => setCampaignLoading(false))
  }, [accessToken])

  async function signIn(event) {
    event.preventDefault()
    setAuthLoading(true)
    setAuthError('')
    try {
      const result = await signInAdmin({
        apiUrl,
        email: authEmail,
        password: authPassword,
      })
      setAccessToken(result.access_token)
      setAdminIdentity(result.user)
      setAuthPassword('')
    } catch (authRequestError) {
      setAuthError(authRequestError.message || 'Admin sign in failed.')
      setAuthPassword('')
    } finally {
      setAuthLoading(false)
    }
  }

  function signOut() {
    setAccessToken('')
    setAdminIdentity(null)
    setData(null)
    setCampaignData(null)
    setRecommendationMetrics(null)
    setLowStockProducts([])
    setAdminOrders([])
    setAuthEmail('')
    setAuthPassword('')
    setError('')
    setCampaignError('')
  }

  async function runCampaign(campaignId) {
    setRunningCampaign(campaignId)
    setCampaignError('')
    try {
      const response = await fetch(`${apiUrl}/api/admin/campaigns/${campaignId}/run`, {
        method: 'POST', headers: adminHeaders(accessToken),
      })
      if (!response.ok) throw new Error('Campaign run failed.')
      const result = await response.json()
      setCampaignResults((current) => ({ ...current, [campaignId]: result }))
      setCampaignData((current) => current ? { ...current, send_log: result.send_log } : current)
    } catch {
      setCampaignError('Could not run this campaign. Check the backend and send log.')
    } finally {
      setRunningCampaign('')
    }
  }

  async function sendTestEmail() {
    setSendingTestEmail(true)
    setCampaignError('')
    try {
      const response = await fetch(`${apiUrl}/api/admin/campaigns/test-email`, {
        method: 'POST', headers: adminHeaders(accessToken),
      })
      if (!response.ok) throw new Error('Test email request failed.')
      const result = await response.json()
      setTestEmailResult(result)
      setCampaignData((current) => current ? { ...current, send_log: result.send_log } : current)
    } catch {
      setCampaignError('Could not run the Gmail test. Check backend output and the send log.')
    } finally {
      setSendingTestEmail(false)
    }
  }

  function requestManualRecipientEmail(event) {
    event.preventDefault()
    setManualEmailError('')
    setManualEmailResult(null)
    void sendManualRecipientEmail()
  }

  async function sendManualRecipientEmail() {
    setSendingManualEmail(true)
    setManualEmailError('')
    setManualEmailResult(null)
    try {
      const result = await sendManualRecipientTestEmail({
        apiUrl,
        recipient: manualRecipient,
        accessToken,
      })
      setManualEmailResult(result)
      setCampaignData((current) => current ? { ...current, send_log: result.send_log } : current)
    } catch (requestError) {
      setManualEmailError(requestError.message || 'Manual test email request failed.')
    } finally {
      setSendingManualEmail(false)
    }
  }

  async function updateStock(productId) {
    setManagementError('')
    const stock = Number(stockDrafts[productId])
    try {
      const response = await fetch(`${apiUrl}/api/admin/products/${productId}/stock`, {
        method: 'PATCH',
        headers: adminHeaders(accessToken, { 'Content-Type': 'application/json' }),
        body: JSON.stringify({ stock }),
      })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(result.detail || 'Inventory update failed.')
      setLowStockProducts((current) => current.map((product) => product.id === productId ? { ...product, stock } : product).filter((product) => product.stock <= 5))
      setStockDrafts((current) => ({ ...current, [productId]: '' }))
    } catch (updateError) {
      setManagementError(updateError.message || 'Inventory update failed.')
    }
  }

  async function updateOrderStatus(orderId) {
    setManagementError('')
    try {
      const response = await fetch(`${apiUrl}/api/admin/orders/${orderId}/status`, {
        method: 'PATCH',
        headers: adminHeaders(accessToken, { 'Content-Type': 'application/json' }),
        body: JSON.stringify({ status: orderStatusDrafts[orderId] }),
      })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(result.detail || 'Order update failed.')
      setAdminOrders((current) => current.map((order) => order.id === orderId ? { ...order, status: result.status } : order))
    } catch (updateError) {
      setManagementError(updateError.message || 'Order update failed.')
    }
  }

  async function downloadSalesCsv() {
    setManagementError('')
    try {
      const response = await fetch(`${apiUrl}/api/admin/reports/sales.csv`, { headers: adminHeaders(accessToken) })
      if (!response.ok) throw new Error('Sales report could not be downloaded.')
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = 'streetlane-weekly-sales.csv'
      link.click()
      URL.revokeObjectURL(url)
    } catch (downloadError) {
      setManagementError(downloadError.message || 'Sales report could not be downloaded.')
    }
  }

  if (error) return <main className="admin-shell"><a className="admin-shop-name" href="/">STREETLANE</a><p className="admin-error">{error}</p></main>
  if (!accessToken) return <main className="admin-shell"><header className="admin-header"><a className="admin-shop-name" href="/">STREETLANE</a><a className="back-to-shop" href="/">View shop</a></header><main className="admin-content"><section className="admin-panel admin-login-panel"><p className="admin-eyebrow">Restricted access</p><h1>Admin sign in</h1><p>Local loopback development opens without sign-in. For hosted admin access, use the account configured in the backend. A missing account can be created or reset with <code>python reset_admin.py</code> from the backend folder.</p><form className="admin-login-form" onSubmit={signIn}><label>Email<input type="email" value={authEmail} onChange={(event) => setAuthEmail(event.target.value)} autoComplete="username" required /></label><label>Password<input type="password" value={authPassword} onChange={(event) => setAuthPassword(event.target.value)} autoComplete="current-password" required /></label><button className="campaign-run-button" type="submit" disabled={authLoading || !authEmail || !authPassword}>{authLoading ? 'Signing in…' : 'Sign in'}</button>{authError && <p className="admin-error" role="alert">{authError}</p>}</form></section></main></main>
  if (!data) return <main className="admin-shell"><a className="admin-shop-name" href="/">STREETLANE</a><p className="admin-loading">Loading dashboard…</p></main>

  const maxSales = Math.max(...data.weekly_sales.map((day) => day.sales), 1)
  const maxSegment = Math.max(...data.segments.map((segment) => segment.customers), 1)

  return <div className="admin-shell">
    <header className="admin-header"><a className="admin-shop-name" href="/">STREETLANE</a><div className="admin-session"><span>{accessToken === LOCAL_ADMIN_ACCESS ? 'Local development' : adminIdentity?.email}</span>{accessToken !== LOCAL_ADMIN_ACCESS && <button className="back-to-shop" onClick={signOut}>Sign out</button>}<a className="back-to-shop" href="/">View shop</a></div></header>
    <main className="admin-content">
      <div className="admin-title"><div><p className="admin-eyebrow">Store overview</p><h1>Admin dashboard</h1></div><div className="admin-title-actions"><span className="data-label">{recommendationMetrics?.data_label || 'Store data'}</span><button className="campaign-run-button" onClick={downloadSalesCsv}>Export weekly sales CSV</button></div></div>

      <section className="summary-grid" aria-label="Store summary">
        <SummaryCard label="Total sales" value={money(data.total_sales)} detail="All recorded purchases" />
        <SummaryCard label="Orders" value={data.orders.toLocaleString('en-IN')} detail="Completed demo orders" />
        <SummaryCard label="Customers" value={data.customers.toLocaleString('en-IN')} detail="In the customer list" />
        <SummaryCard label="Abandoned carts" value={data.abandoned_carts.toLocaleString('en-IN')} detail="Open for at least 24 hours" />
      </section>

      <section className="admin-panel behavioral-funnel-panel" aria-labelledby="funnel-heading">
        <div className="admin-panel-heading"><div><h2 id="funnel-heading">Customer activity funnel</h2><p>Distinct customers seen across recorded events; not session-level conversion.</p></div></div>
        <div className="behavioral-funnel-grid">
          <SummaryCard label="Viewed products" value={data.behavioral_funnel.viewers} detail="Distinct customers with a view" />
          <SummaryCard label="Added to cart" value={data.behavioral_funnel.cart_customers} detail="Distinct customers with a cart event" />
          <SummaryCard label="Purchased" value={data.behavioral_funnel.purchasers} detail="Distinct customers with a purchase" />
          <SummaryCard label="View to cart" value={data.behavioral_funnel.view_to_cart_customer_rate === null ? '—' : `${(data.behavioral_funnel.view_to_cart_customer_rate * 100).toFixed(1)}%`} detail="Customer overlap rate" />
          <SummaryCard label="Cart to purchase" value={data.behavioral_funnel.cart_to_purchase_customer_rate === null ? '—' : `${(data.behavioral_funnel.cart_to_purchase_customer_rate * 100).toFixed(1)}%`} detail="Customer overlap rate" />
        </div>
      </section>

      <section className="admin-panel low-stock-panel" aria-labelledby="low-stock-heading">
        <div className="admin-panel-heading"><div><h2 id="low-stock-heading">Low stock</h2><p>Products with five or fewer units</p></div></div>
        {lowStockProducts.length ? <div className="campaign-log-wrap"><table className="campaign-log"><thead><tr><th>Product</th><th>Category</th><th>Available</th><th>Set stock</th><th>Action</th></tr></thead><tbody>
          {lowStockProducts.map((product) => <tr key={product.id}><td>{product.name}</td><td>{product.category}</td><td>{product.stock}</td>
            <td><input className="inventory-stock-input" type="number" min="0" max="1000000" value={stockDrafts[product.id] ?? product.stock} onChange={(event) => setStockDrafts((current) => ({ ...current, [product.id]: event.target.value }))} /></td>
            <td><button className="campaign-run-button" onClick={() => updateStock(product.id)}>Save</button></td>
          </tr>)}
        </tbody></table></div> : <p className="admin-empty">No products are at or below the low-stock threshold.</p>}
        {managementError && <p className="admin-error" role="alert">{managementError}</p>}
      </section>

      <section className="admin-panel admin-orders-panel" aria-labelledby="admin-orders-heading">
        <div className="admin-panel-heading"><div><h2 id="admin-orders-heading">Order management</h2><p>Demo orders and fulfilment status</p></div></div>
        {adminOrders.length ? <div className="campaign-log-wrap"><table className="campaign-log"><thead><tr><th>Order</th><th>Customer</th><th>Total</th><th>Status</th><th>Update status</th></tr></thead><tbody>
          {adminOrders.map((order) => <tr key={order.id}><td>{order.id}</td><td>{order.customer_id}</td><td>{money(order.total)}</td><td>{order.status}</td>
            <td><select value={orderStatusDrafts[order.id] ?? order.status} onChange={(event) => setOrderStatusDrafts((current) => ({ ...current, [order.id]: event.target.value }))}>
              {['pending', 'confirmed', 'processing', 'shipped', 'delivered', 'cancelled', 'demo_complete'].map((status) => <option key={status}>{status}</option>)}
            </select><button className="campaign-run-button" onClick={() => updateOrderStatus(order.id)}>Save</button></td>
          </tr>)}
        </tbody></table></div> : <p className="admin-empty">No orders have been placed.</p>}
        {managementError && <p className="admin-error" role="alert">{managementError}</p>}
      </section>

      <section className="admin-panel recommendation-evaluation" aria-labelledby="recommendation-evaluation-heading">
        <div className="admin-panel-heading"><div><h2 id="recommendation-evaluation-heading">Recommendation evaluation</h2><p>Temporal last-purchase holdout · top 5 · {recommendationMetrics?.data_label || 'Loading data label'}</p></div></div>
        {!recommendationMetrics?.customers_evaluated ? <p className="admin-empty">Not enough customer purchase history to calculate held-out metrics.</p> : <>
          <p className="recommendation-evaluation-count">Evaluated on {recommendationMetrics.customers_evaluated} customers. Historical holdout results are a diagnostic, not a guarantee of future performance.</p>
          <div className="recommendation-metric-grid">{['precision', 'recall', 'ndcg'].map((metric) => {
            const key = `${metric}@${recommendationMetrics.cutoff}`
            const hybridValue = recommendationMetrics.hybrid[key]
            const baselineValue = recommendationMetrics.popularity[key]
            return <article key={metric}><strong>{metric.toUpperCase()}@{recommendationMetrics.cutoff}</strong><span>Hybrid {hybridValue === null ? '—' : `${(hybridValue * 100).toFixed(1)}%`}</span><span>Popularity baseline {baselineValue === null ? '—' : `${(baselineValue * 100).toFixed(1)}%`}</span></article>
          })}</div>
        </>}
      </section>

      <section className="admin-panel campaign-panel" aria-labelledby="campaign-heading">
        <div className="admin-panel-heading campaign-panel-heading">
          <div><h2 id="campaign-heading">Automated email campaigns</h2><p>Abandoned cart and inactive customer follow-ups</p></div>
          {campaignData && <span className={`campaign-mode ${campaignData.test_mode ? 'is-test' : 'is-live'}`}>
            {campaignData.test_mode ? 'Test mode ON' : 'Live sending ON'}
          </span>}
        </div>
        {campaignLoading ? <p className="admin-loading">Loading campaign settings…</p> : campaignError && !campaignData ? <p className="admin-error">{campaignError}</p> : campaignData && <>
          <p className="campaign-safety-note">
            {campaignData.test_mode
              ? `Automated campaign runs send only to ${campaignData.test_email || 'the configured TEST_EMAIL'}. Sample customer addresses are not recipients. The manual test below sends one message only to the address you enter.`
              : 'Live sending is enabled. Campaigns can go to eligible customer email addresses.'}
            {!campaignData.email_configured && ' Gmail SMTP is not configured, so campaign runs create email previews.'}
          </p>
          <div className="campaign-test-action">
            <button className="campaign-run-button" disabled={sendingTestEmail} onClick={sendTestEmail}>
              {sendingTestEmail ? 'Sending test…' : 'Send test email'}
            </button>
            <span>This button addresses TEST_EMAIL only.</span>
            {testEmailResult && <div className={`campaign-test-result status-${testEmailResult.status}`} role={testEmailResult.status === 'failed' ? 'alert' : 'status'}>
              <strong>{testEmailResult.status === 'sent' ? 'Test email sent' : testEmailResult.status === 'failed' ? 'Test email failed' : 'Email preview'}</strong>
              <span>{testEmailResult.detail}</span>
              {testEmailResult.status === 'preview' && <pre>{testEmailResult.text}</pre>}
            </div>}
          </div>
          <form className="manual-test-email" onSubmit={requestManualRecipientEmail}>
            <div className="manual-test-email-copy">
              <h3>One email to an entered Gmail address</h3>
              <p>This sends one test message to the address below. It does not run either campaign.</p>
            </div>
            <label>
              Client Gmail address
              <input
                type="email"
                value={manualRecipient}
                onChange={(event) => setManualRecipient(event.target.value)}
                placeholder="client@gmail.com"
                autoComplete="email"
                required
              />
            </label>
            <button
              className="campaign-run-button"
              type="submit"
              disabled={!campaignData.test_mode || sendingManualEmail || !manualRecipient.trim()}
            >
              {sendingManualEmail ? 'Sendingâ€¦' : 'Send Test Email'}
            </button>
            {!campaignData.test_mode && <p className="admin-error" role="alert">Turn CAMPAIGN_TEST_MODE on before sending a manual test email.</p>}
            {manualEmailError && <p className="admin-error" role="alert">{manualEmailError}</p>}
            {manualEmailResult && <div className={`campaign-test-result status-${manualEmailResult.status}`} role={manualEmailResult.status === 'failed' ? 'alert' : 'status'}>
              <strong>{manualEmailResult.status === 'sent' ? 'Test email sent' : manualEmailResult.status === 'failed' ? 'Test email failed' : 'Email preview'}</strong>
              <span>To: {manualEmailResult.recipient}</span>
              <span>{manualEmailResult.detail}</span>
              {manualEmailResult.status === 'preview' && <pre>{manualEmailResult.text}</pre>}
            </div>}
          </form>
          <div className="campaign-card-grid">
            {campaignData.campaigns.map((campaign) => {
              const result = campaignResults[campaign.id]
              return <article className="campaign-card" key={campaign.id}>
                <div><h3>{campaign.name}</h3><p>{campaign.description}</p></div>
                <button className="campaign-run-button" disabled={Boolean(runningCampaign)} onClick={() => runCampaign(campaign.id)}>
                  {runningCampaign === campaign.id ? 'Running…' : 'Run now'}
                </button>
                {result && <div className="campaign-result" role="status">
                  <strong>Run complete</strong>
                  <span>{result.summary.sent} sent · {result.summary.preview} preview · {result.summary.skipped} skipped · {result.summary.failed} failed</span>
                  {result.previews.map((preview) => <div className="campaign-preview" key={preview.id}>
                    <p><b>Preview for {preview.customer_name}</b><br />To: {preview.recipient || 'Set TEST_EMAIL'}<br />Subject: {preview.subject}</p>
                    <pre>{preview.text}</pre>
                  </div>)}
                </div>}
              </article>
            })}
          </div>
          {campaignError && <p className="admin-error" role="alert">{campaignError}</p>}
          <div className="campaign-log-heading"><h3>Send log</h3><span>Latest 50 entries</span></div>
          {campaignData.send_log.length ? <div className="campaign-log-wrap"><table className="campaign-log">
            <thead><tr><th>Time</th><th>Campaign</th><th>Customer</th><th>Recipient</th><th>Status</th><th>Details</th></tr></thead>
            <tbody>{campaignData.send_log.map((entry) => <tr key={entry.id}>
              <td>{new Date(entry.timestamp).toLocaleString()}</td><td>{entry.campaign_name}</td><td>{entry.customer_name}</td>
              <td>{entry.recipient || '—'}</td><td><span className={`campaign-log-status status-${entry.status}`}>{entry.status}</span></td><td>{entry.detail || '—'}</td>
            </tr>)}</tbody>
          </table></div> : <p className="admin-empty">No campaign runs yet.</p>}
        </>}
      </section>

      <section className="admin-chart-grid">
        <article className="admin-panel">
          <div className="admin-panel-heading"><div><h2>Weekly sales</h2><p>Sales by day · last 7 days</p></div></div>
          <div className="weekly-chart" role="img" aria-label="Bar chart of sales for the last seven days">
            {data.weekly_sales.map((day) => <div className="weekly-column" key={day.date} title={`${day.date}: ${money(day.sales)}`}>
              <strong>{money(day.sales)}</strong><div className="weekly-track"><span style={{ height: `${Math.max(3, day.sales / maxSales * 100)}%` }} /></div>
              <small>{new Date(`${day.date}T12:00:00`).toLocaleDateString('en-IN', { weekday: 'short' })}</small>
            </div>)}
          </div>
        </article>

        <article className="admin-panel">
          <div className="admin-panel-heading"><div><h2>Customer segments</h2><p>Groups from customer RFM values</p></div></div>
          <div className="segment-bars" role="img" aria-label="Bar chart of customer segment counts">
            {data.segments.map((segment) => <div className="segment-line" key={segment.name}>
              <div className="segment-label"><span>{segment.name}</span><strong>{segment.customers}</strong></div>
              <div className="segment-track"><span style={{ width: `${segment.customers / maxSegment * 100}%` }} /></div>
            </div>)}
          </div>
        </article>
      </section>

      <section className="admin-lower-grid">
        <article className="admin-panel">
          <div className="admin-panel-heading"><div><h2>Top products</h2><p>Ranked by units sold</p></div></div>
          {data.top_products.length ? <ol className="top-products">{data.top_products.map((product, index) => <li key={product.id}>
            <span className="product-rank">{String(index + 1).padStart(2, '0')}</span>
            <span className="top-product-name">{product.name}<small>{product.units_sold} units sold</small></span>
            <strong>{money(product.sales)}</strong>
          </li>)}</ol> : <p className="admin-empty">No purchases recorded yet.</p>}
        </article>

        <article className="admin-panel rfm-panel">
          <div className="admin-panel-heading"><div><h2>Customer RFM</h2><p>Recency, order frequency, and total spend</p></div></div>
          <div className="rfm-table-wrap"><table className="rfm-table"><thead><tr><th>Customer</th><th>Recency</th><th>Orders</th><th>Spend</th><th>Segment</th></tr></thead>
            <tbody>{data.rfm.map((customer) => <tr key={customer.customer_id}>
              <td>{customer.name}</td><td>{customer.has_purchase ? `${customer.recency_days} days` : 'No purchase'}</td>
              <td>{customer.frequency}</td><td>{money(customer.monetary)}</td><td><span className="segment-tag">{customer.segment}</span></td>
            </tr>)}</tbody>
          </table></div>
        </article>
      </section>
      <footer className="admin-footer">STREETLANE <span>Admin view</span></footer>
    </main>
  </div>
}
