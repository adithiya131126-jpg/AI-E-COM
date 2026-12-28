import { useEffect, useMemo, useState } from 'react'

const apiUrl = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')
let storeAccessToken = ''
function setStoreAccessToken(token) { storeAccessToken = token || '' }
const categories = ['Sneakers', 'Hoodies', 'T-shirts', 'Caps', 'Bags']
const money = (value) => `₹${Number(value || 0).toLocaleString('en-IN')}`
const categorySlug = (category) => ({ Sneakers: 'sneakers', Hoodies: 'hoodies', 'T-shirts': 'tshirts', Caps: 'caps', Bags: 'bags' }[category] || 'sneakers')
const categoryPhoto = (product, index = null) => {
  const productNumber = Number(String(product.id || '').replace(/\D/g, '')) || 1
  const categoryIndex = index ?? ((productNumber - 1) % 20) % 4 + 1
  return `/images/categories/${categorySlug(product.category)}-${categoryIndex}.jpg`
}

async function request(path, options) {
  const headers = { ...(options?.headers || {}) }
  if (storeAccessToken) headers.Authorization = `Bearer ${storeAccessToken}`
  const response = await fetch(`${apiUrl}${path}`, { ...options, headers })
  if (!response.ok) {
    const result = await response.json().catch(() => ({}))
    throw new Error(result.detail || 'Store request failed')
  }
  return response.json()
}

function ProductPhoto({ product }) {
  const [sourceIndex, setSourceIndex] = useState(0)
  const sources = [product.image_url, categoryPhoto(product)].filter((source, index, all) => source && all.indexOf(source) === index)
  useEffect(() => setSourceIndex(0), [product.id, product.image_url])

  if (sources[sourceIndex]) {
    return <img className="street-photo" src={sources[sourceIndex]} alt={product.name} loading="lazy" onError={() => setSourceIndex((index) => index + 1)} />
  }
  return <div className={`street-photo-placeholder tone-${product.tone || 'black'}`} role="img" aria-label={`${product.name} photo placeholder`}>
    <span>{product.category}</span><small>Product photo</small>
  </div>
}

function ProductCard({ product, saved, onSave, onAdd, onOpen, compact = false }) {
  return <article className={`street-product-card ${compact ? 'compact-card' : ''}`}>
    <button className="street-photo-link" onClick={() => onOpen(product)} aria-label={`Open ${product.name}`}><ProductPhoto product={product} /></button>
    <div className="street-product-info">
      <p className="street-product-category">{product.category}</p>
      <button className="street-product-title" onClick={() => onOpen(product)}>{product.name}</button>
      {product.reason && <p className="street-product-reason">{product.reason}</p>}
      <div className="street-product-actions"><strong>{money(product.price)}</strong>
        <button className="street-add-button" onClick={() => onAdd(product)}>Add to cart</button>
      </div>
      <button className={`street-save-button ${saved ? 'is-saved' : ''}`} onClick={() => onSave(product.id)}>{saved ? 'Saved' : 'Save to wishlist'}</button>
    </div>
  </article>
}

function StoreHeader({ customers, customerId, demoMode, account, cartCount, savedCount, orderCount, search, onCustomer, onAccount, onSignOut, onSearch, onSubmitSearch, onCart, onWishlist, onOrders, onHome, onShop, menuOpen, onMenu, onCategory }) {
  return <>
    <div className="street-offer-strip"><span>FREE DEMO DELIVERY · EVERY ORDER</span><button onClick={onShop}>Shop the latest drop ↗</button></div>
    <header className="street-header">
      <button className="street-wordmark" onClick={onHome}>STREETLANE</button>
      <div className="street-header-menu">
        <button className="street-menu-button" aria-expanded={menuOpen} onClick={onMenu}>Categories <span>{menuOpen ? '−' : '+'}</span></button>
        {menuOpen && <div className="street-category-menu">
          <button onClick={() => onCategory('All')}>All products</button>
          {categories.map((category) => <button key={category} onClick={() => onCategory(category)}>{category}</button>)}
        </div>}
      </div>
      <form className="street-search" onSubmit={onSubmitSearch}>
        <label className="sr-only" htmlFor="street-search-input">Search products</label>
        <input id="street-search-input" value={search} onChange={(event) => onSearch(event.target.value)} placeholder="Search the drop" />
        <button type="submit">Search</button>
      </form>
      <div className="street-header-actions">
        {demoMode && <label className="street-customer-select"><span className="sr-only">Demo customer</span>
          <select value={customerId} onChange={(event) => onCustomer(event.target.value)}>
            {customers.map((customer) => <option key={customer.id} value={customer.id}>Demo customer · {customer.name}</option>)}
          </select>
        </label>}
        {!demoMode && <button className="street-header-link" onClick={account ? onSignOut : onAccount}>{account ? account.email : 'Sign in'}</button>}
        <button className="street-header-link" onClick={onWishlist}>Wishlist <b>{savedCount}</b></button>
        <button className="street-header-link" onClick={onCart}>Cart <b>{cartCount}</b></button>
        <button className="street-header-link" onClick={onOrders}>Orders <b>{orderCount}</b></button>
        <a className="street-admin-link" href="/admin">Admin</a>
      </div>
    </header>
  </>
}

export default function StreetlaneStore() {
  const [customers, setCustomers] = useState([])
  const [customerId, setCustomerId] = useState('')
  const [demoMode, setDemoMode] = useState(true)
  const [account, setAccount] = useState(null)
  const [accountMode, setAccountMode] = useState('login')
  const [accountForm, setAccountForm] = useState({ email: '', password: '', name: '' })
  const [accountError, setAccountError] = useState('')
  const [accountBusy, setAccountBusy] = useState(false)
  const [products, setProducts] = useState([])
  const [recommendations, setRecommendations] = useState([])
  const [relatedProducts, setRelatedProducts] = useState([])
  const [productReviewData, setProductReviewData] = useState({ average_rating: null, review_count: 0, reviews: [] })
  const [reviewForm, setReviewForm] = useState({ rating: '5', title: '', body: '' })
  const [reviewMessage, setReviewMessage] = useState('')
  const [cart, setCart] = useState([])
  const [orders, setOrders] = useState([])
  const [savedIds, setSavedIds] = useState([])
  const [search, setSearch] = useState('')
  const [activeCategory, setActiveCategory] = useState('All')
  const [showAll, setShowAll] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [drawer, setDrawer] = useState('')
  const [path, setPath] = useState(window.location.pathname)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    const updatePath = () => setPath(window.location.pathname)
    window.addEventListener('popstate', updatePath)
    return () => window.removeEventListener('popstate', updatePath)
  }, [])

  useEffect(() => {
    Promise.all([request('/api/runtime'), request('/api/products')])
      .then(async ([runtime, productRows]) => {
        const customerRows = runtime.demo_mode ? await request('/api/customers') : []
        setDemoMode(runtime.demo_mode)
        setCustomers(customerRows)
        setProducts(productRows)
        if (runtime.demo_mode) {
          const remembered = localStorage.getItem('streetlane-customer')
          setCustomerId(customerRows.some((customer) => customer.id === remembered) ? remembered : customerRows[0]?.id || '')
        } else {
          localStorage.removeItem('streetlane-customer')
          setCustomerId('')
        }
      })
      .catch(() => setNotice('Could not connect to the store API. Start the backend and refresh.'))
  }, [])

  useEffect(() => {
    if (!customerId) return
    if (demoMode) localStorage.setItem('streetlane-customer', customerId)
    Promise.all([
      request(`/api/recommendations/${customerId}`),
      request(`/api/cart/${customerId}`),
      request(`/api/wishlist/${customerId}`),
      request(`/api/orders/${customerId}`),
    ])
      .then(([picks, customerCart, wishlistIds, customerOrders]) => {
        setRecommendations(picks)
        setCart(customerCart)
        setSavedIds(wishlistIds)
        setOrders(customerOrders)
      })
      .catch(() => setNotice('Could not load this customer’s data.'))
  }, [customerId])

  useEffect(() => {
    if (demoMode || customerId) return
    request('/api/popular').then(setRecommendations).catch(() => setRecommendations([]))
  }, [demoMode, customerId])

  const customer = customers.find((item) => item.id === customerId)
  const cartCount = cart.reduce((sum, item) => sum + item.quantity, 0)
  const cartTotal = cart.reduce((sum, item) => sum + item.price * item.quantity, 0)
  const savedProducts = products.filter((product) => savedIds.includes(product.id))
  const productId = path.startsWith('/product/') ? path.split('/')[2] : ''
  const selectedProduct = products.find((product) => product.id === productId)

  useEffect(() => {
    if (!selectedProduct) {
      setRelatedProducts([])
      return
    }
    request(`/api/recommendations/frequently-bought-together/${selectedProduct.id}`)
      .then(setRelatedProducts)
      .catch(() => setRelatedProducts([]))
    request(`/api/products/${selectedProduct.id}/reviews`)
      .then(setProductReviewData)
      .catch(() => setProductReviewData({ average_rating: null, review_count: 0, reviews: [] }))
  }, [selectedProduct?.id])
  const arrivals = useMemo(() => {
    const query = search.trim().toLocaleLowerCase()
    return [...products]
      .filter((product) => activeCategory === 'All' || product.category === activeCategory)
      .filter((product) => !query || `${product.name} ${product.category} ${product.subcategory || ''}`.toLocaleLowerCase().includes(query))
      .sort((a, b) => b.id.localeCompare(a.id))
      .slice(0, query || activeCategory !== 'All' || showAll ? products.length : 8)
  }, [activeCategory, products, search, showAll])

  function navigate(nextPath) {
    window.history.pushState({}, '', nextPath)
    setPath(nextPath)
    setDrawer('')
    window.scrollTo(0, 0)
  }

  function chooseCategory(category) {
    setActiveCategory(category)
    setSearch('')
    setShowAll(true)
    setMenuOpen(false)
    if (path !== '/') navigate('/')
    setTimeout(() => document.getElementById('new-arrivals')?.scrollIntoView({ behavior: 'smooth' }), 0)
  }

  function shopNow() {
    setActiveCategory('All')
    setSearch('')
    setShowAll(false)
    if (path !== '/') navigate('/')
    setTimeout(() => document.getElementById('new-arrivals')?.scrollIntoView({ behavior: 'smooth' }), 0)
  }

  async function toggleSaved(productIdToToggle) {
    if (!customerId) { setDrawer('account'); return null }
    try {
      const result = await request('/api/wishlist/toggle', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ customer_id: customerId, product_id: productIdToToggle }),
      })
      setSavedIds(result.product_ids)
      return result.saved
    } catch {
      setNotice('Could not update your wishlist.')
      return null
    }
  }

  async function addToCart(product) {
    if (!customerId) { setDrawer('account'); return }
    try {
      const updated = await request('/api/cart/add', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ customer_id: customerId, product_id: product.id }),
      })
      setCart(updated)
      setNotice(`${product.name} added to cart`)
    } catch {
      setNotice('Could not add this item to your cart.')
    }
  }

  async function changeQuantity(productIdToUpdate, quantity) {
    if (!customerId) { setDrawer('account'); return }
    try {
      const updated = await request('/api/cart/update', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ customer_id: customerId, product_id: productIdToUpdate, quantity }),
      })
      setCart(updated)
    } catch {
      setNotice('Could not update that quantity.')
    }
  }

  async function removeFromCart(productIdToRemove) {
    if (!customerId) { setDrawer('account'); return }
    try {
      const updated = await request('/api/cart/remove', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ customer_id: customerId, product_id: productIdToRemove }),
      })
      setCart(updated)
    } catch {
      setNotice('Could not remove that item.')
    }
  }

  async function checkout() {
    if (!customerId) { setDrawer('account'); return }
    try {
      const order = await request('/api/checkout', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ customer_id: customerId }),
      })
      setCart([])
      setOrders(await request(`/api/orders/${customerId}`))
      setDrawer('')
      setNotice(`Demo order placed · ${money(order.total)}`)
    } catch {
      setNotice('Checkout could not be completed. Try again.')
    }
  }

  function openProduct(product) {
    if (customerId) request('/api/events', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ customer_id: customerId, product_id: product.id, event_type: 'view' }),
    }).catch(() => setNotice('The product opened, but its view was not saved.'))
    navigate(`/product/${product.id}`)
  }

  async function submitAccount(event) {
    event.preventDefault()
    setAccountError('')
    setAccountBusy(true)
    try {
      const result = await request(accountMode === 'login' ? '/api/auth/login' : '/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(accountMode === 'login'
          ? { email: accountForm.email, password: accountForm.password }
          : { email: accountForm.email, password: accountForm.password, name: accountForm.name, marketing_consent: false }),
      })
      if (result.user?.role !== 'customer') throw new Error('Use a customer account to sign in to the storefront.')
      setStoreAccessToken(result.access_token)
      setAccount(result.user)
      setCustomerId(result.user.id)
      setAccountForm({ email: '', password: '', name: '' })
      setDrawer('')
      setNotice(`Signed in as ${result.user.email}`)
    } catch (error) {
      setAccountError(error.message || 'Account request failed.')
    } finally {
      setAccountForm((current) => ({ ...current, password: '' }))
      setAccountBusy(false)
    }
  }

  function signOutCustomer() {
    setStoreAccessToken('')
    setAccount(null)
    setCustomerId('')
    setCart([])
    setOrders([])
    setSavedIds([])
    setDrawer('')
    setNotice('You have signed out.')
  }

  function submitSearch(event) {
    event.preventDefault()
    setActiveCategory('All')
    if (path !== '/') navigate('/')
    setTimeout(() => document.getElementById('new-arrivals')?.scrollIntoView({ behavior: 'smooth' }), 0)
  }

  async function saveButton(productIdToToggle) {
    const saved = await toggleSaved(productIdToToggle)
    if (saved !== null) setNotice(saved ? 'Saved to wishlist' : 'Removed from wishlist')
  }

  async function submitProductReview(event) {
    event.preventDefault()
    if (!selectedProduct) return
    setReviewMessage('')
    try {
      await request('/api/reviews', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          customer_id: customerId,
          product_id: selectedProduct.id,
          rating: Number(reviewForm.rating),
          title: reviewForm.title,
          body: reviewForm.body,
        }),
      })
      setProductReviewData(await request(`/api/products/${selectedProduct.id}/reviews`))
      setReviewForm({ rating: '5', title: '', body: '' })
      setReviewMessage('Your verified-purchase review was added.')
    } catch (reviewError) {
      setReviewMessage(reviewError.message === 'Store request failed' ? 'A completed demo order for this product is required, or this product already has your review.' : 'Could not save the review.')
    }
  }

  return <div className="streetlane-app">
    <StoreHeader customers={customers} customerId={customerId} demoMode={demoMode} account={account}
      cartCount={cartCount} savedCount={savedIds.length} orderCount={orders.length} search={search} onCustomer={setCustomerId}
      onAccount={() => { setAccountMode('login'); setAccountError(''); setDrawer('account') }} onSignOut={signOutCustomer}
      onSearch={(value) => { setSearch(value); setActiveCategory('All'); setShowAll(true) }} onSubmitSearch={submitSearch}
      onCart={() => setDrawer(!demoMode && !customerId ? 'account' : 'cart')} onWishlist={() => setDrawer(!demoMode && !customerId ? 'account' : 'wishlist')} onOrders={() => setDrawer(!demoMode && !customerId ? 'account' : 'orders')} onHome={() => navigate('/')}
      onShop={shopNow}
      menuOpen={menuOpen} onMenu={() => setMenuOpen((open) => !open)} onCategory={chooseCategory} />

    {notice && <div className="street-notice" role="status"><span>{notice}</span><button onClick={() => setNotice('')} aria-label="Dismiss">×</button></div>}

    {selectedProduct ? <main className="street-product-page">
      <button className="street-back-link" onClick={() => navigate('/')}>← Back to the drop</button>
      <div className="street-detail-layout">
        <div className="street-detail-photo"><ProductPhoto product={selectedProduct} /></div>
        <section className="street-detail-copy">
          <p className="street-product-category">{selectedProduct.category}</p>
          <h1>{selectedProduct.name}</h1>
          <strong className="street-detail-price">{money(selectedProduct.price)}</strong>
          <p className="street-detail-description">{selectedProduct.description}</p>
          {demoMode && <p className="street-demo-note">Fictional demo product. Mock checkout only.</p>}
          <button className="street-primary-button" onClick={() => addToCart(selectedProduct)}>Add to cart</button>
          <button className={`street-detail-save ${savedIds.includes(selectedProduct.id) ? 'is-saved' : ''}`} onClick={() => saveButton(selectedProduct.id)}>
            {savedIds.includes(selectedProduct.id) ? 'Saved to wishlist' : 'Save to wishlist'}
          </button>
        </section>
      </div>
      {relatedProducts.length > 0 && <section className="street-section street-related-section">
        <div className="street-section-heading"><div><p className="street-kicker">ORDER HISTORY SIGNALS</p><h2>Frequently bought together</h2></div></div>
        <div className="street-product-grid">{relatedProducts.map((product) => <ProductCard key={product.id} product={product}
          saved={savedIds.includes(product.id)} onSave={saveButton} onAdd={addToCart} onOpen={openProduct} />)}</div>
      </section>}
      <section className="street-section street-reviews-section" aria-labelledby="reviews-heading">
        <div className="street-section-heading"><div><p className="street-kicker">VERIFIED DEMO PURCHASES</p><h2 id="reviews-heading">Customer reviews</h2></div>
          <span>{productReviewData.review_count ? `${productReviewData.average_rating} / 5 · ${productReviewData.review_count} reviews` : 'No reviews yet'}</span></div>
        {productReviewData.reviews.map((review) => <article className="street-review-card" key={review.id}>
          <strong>{review.title}</strong><span>{'★'.repeat(review.rating)}{'☆'.repeat(5 - review.rating)}</span><p>{review.body}</p><small>Verified demo purchase</small>
        </article>)}
        {customerId && <form className="street-review-form" onSubmit={submitProductReview}>
          <h3>Review after your demo order</h3>
          <label>Rating<select value={reviewForm.rating} onChange={(event) => setReviewForm((current) => ({ ...current, rating: event.target.value }))}>{[5, 4, 3, 2, 1].map((rating) => <option key={rating} value={rating}>{rating} stars</option>)}</select></label>
          <label>Title<input value={reviewForm.title} maxLength={200} onChange={(event) => setReviewForm((current) => ({ ...current, title: event.target.value }))} required /></label>
          <label>Review<textarea value={reviewForm.body} maxLength={3000} onChange={(event) => setReviewForm((current) => ({ ...current, body: event.target.value }))} required /></label>
          <button className="street-primary-button" type="submit">Submit review</button>
          {reviewMessage && <p role="status">{reviewMessage}</p>}
        </form>}
      </section>
    </main> : <main>
      <section className="street-hero">
        <div className="street-hero-copy"><p className="street-kicker">STREETLANE / CITY GOODS</p><h1>Make room<br />for the next<br /><em>rotation.</em></h1>
          <p>Streetwear staples, made for your everyday route.</p><button className="street-hero-button" onClick={shopNow}>Shop now <span>↗</span></button>
        </div>
        <div className="street-hero-art" aria-hidden="true"><div className="hero-art-block block-one" /><div className="hero-art-block block-two" /><div className="hero-art-label">NEW<br />DROP<br /><b>01</b></div></div>
      </section>

      <section className="street-section street-category-section">
        <div className="street-section-heading"><div><p className="street-kicker">FIND YOUR LANE</p><h2>Shop by category</h2></div>
          <button className="street-text-button" onClick={() => chooseCategory('All')}>View all gear ↗</button></div>
        <div className="street-category-grid">{categories.map((category, index) => <button className={`street-category-tile category-tile-${index + 1}`} key={category} onClick={() => chooseCategory(category)}>
          <span className="street-category-photos" aria-hidden="true">{[1, 2, 3, 4].map((photoIndex) => <img key={photoIndex} src={`/images/categories/${categorySlug(category)}-${photoIndex}.jpg`} alt="" loading="lazy" />)}</span>
          <span className="category-index">0{index + 1} / 05</span><strong>{category}</strong><span className="category-arrow">↗</span>
        </button>)}</div>
      </section>

      <section className="street-section street-recommend-section">
        <div className="street-section-heading"><div><p className="street-kicker">PICKED FROM YOUR ACTIVITY</p><h2>Recommended for you</h2></div>
          <span className="street-customer-note">{demoMode ? (customer ? `For ${customer.name}` : 'Demo customer') : account ? `For ${account.name}` : 'Popular picks'}</span></div>
        {recommendations.length ? <div className="street-product-grid recommended-grid">{recommendations.map((product) => <ProductCard key={product.id} product={product}
          saved={savedIds.includes(product.id)} onSave={saveButton} onAdd={addToCart} onOpen={openProduct} compact />)}</div>
          : <p className="street-empty">Loading recommendations…</p>}
      </section>

      <section className="street-section street-arrivals-section" id="new-arrivals">
        <div className="street-section-heading"><div><p className="street-kicker">FRESH OFF THE RACK</p>
          <h2>{search.trim() ? 'Search results' : activeCategory === 'All' ? 'New arrivals' : `${activeCategory} arrivals`}</h2></div>
          {(activeCategory !== 'All' || search || showAll) && <button className="street-text-button" onClick={() => { setActiveCategory('All'); setSearch(''); setShowAll(false) }}>Show latest drop ×</button>}
        </div>
        {!arrivals.length ? <p className="street-empty">No products match. Try another search.</p> : <div className="street-product-grid arrivals-grid">
          {arrivals.map((product) => <ProductCard key={product.id} product={product} saved={savedIds.includes(product.id)} onSave={saveButton} onAdd={addToCart} onOpen={openProduct} />)}
        </div>}
      </section>

      <section className="street-promo"><div><p className="street-kicker">STREETLANE / LATEST ROTATION</p><h2>Find your next<br />everyday piece.</h2></div>
        <button className="street-promo-button" onClick={shopNow}>Shop new arrivals <span>↗</span></button></section>
    </main>}

    <footer className="street-footer"><button className="street-wordmark" onClick={() => navigate('/')}>STREETLANE</button>
      <p>Fictional demo shop · Prices shown in Indian rupees · Mock checkout only</p><span>© STREETLANE DEMO</span></footer>

    {drawer && <div className="street-overlay" onMouseDown={(event) => { if (event.target === event.currentTarget) setDrawer('') }}>
      <section className="street-drawer" role="dialog" aria-modal="true" aria-label={drawer === 'account' ? 'Customer account' : drawer === 'cart' ? 'Shopping cart' : drawer === 'orders' ? 'Order history' : 'Wishlist'}>
        <div className="street-drawer-heading"><div><p className="street-kicker">STREETLANE</p><h2>{drawer === 'account' ? (account ? 'Your account' : accountMode === 'login' ? 'Sign in' : 'Create account') : drawer === 'cart' ? 'Your cart' : drawer === 'orders' ? 'Order history' : 'Wishlist'}</h2></div>
          <button className="street-close-button" onClick={() => setDrawer('')} aria-label="Close panel">×</button></div>
        {drawer === 'account' ? account ? <div className="street-drawer-empty"><p>Signed in as {account.email}</p><button className="street-primary-button" onClick={signOutCustomer}>Sign out</button></div> : <form className="street-account-form" onSubmit={submitAccount}>
          {accountMode === 'register' && <label>Name<input autoComplete="name" maxLength={160} value={accountForm.name} onChange={(event) => setAccountForm((current) => ({ ...current, name: event.target.value }))} required /></label>}
          <label>Email<input type="email" autoComplete="email" value={accountForm.email} onChange={(event) => setAccountForm((current) => ({ ...current, email: event.target.value }))} required /></label>
          <label>Password<input type="password" autoComplete={accountMode === 'login' ? 'current-password' : 'new-password'} minLength={accountMode === 'register' ? 12 : 1} maxLength={256} value={accountForm.password} onChange={(event) => setAccountForm((current) => ({ ...current, password: event.target.value }))} required /></label>
          <button className="street-primary-button" type="submit" disabled={accountBusy}>{accountBusy ? 'Please wait…' : accountMode === 'login' ? 'Sign in' : 'Create account'}</button>
          {accountError && <p className="admin-error" role="alert">{accountError}</p>}
          <button type="button" className="street-text-button" onClick={() => { setAccountMode((mode) => mode === 'login' ? 'register' : 'login'); setAccountError('') }}>{accountMode === 'login' ? 'New here? Create an account' : 'Already registered? Sign in'}</button>
        </form>
          : drawer === 'orders' ? orders.length ? <div className="street-drawer-items">{[...orders].reverse().map((order) => <article className="street-order-row" key={order.id}>
          <div><strong>Order {order.id}</strong><small>{new Date(order.created_at).toLocaleString()}</small><small>{order.status} Â· {money(order.total)}</small></div>
          <ul>{(order.items || []).map((item) => <li key={item.product_id}>{item.quantity} × {item.product_name}</li>)}</ul>
        </article>)}</div> : <div className="street-drawer-empty"><p>No demo orders yet.</p><button className="street-primary-button" onClick={() => { setDrawer(''); shopNow() }}>Shop the drop</button></div>
          : drawer === 'cart' ? cart.length ? <>
          <div className="street-drawer-items">{cart.map((item) => <article className="street-cart-row" key={item.id}>
            <div className="street-cart-photo"><ProductPhoto product={item} /></div>
            <div className="street-cart-info"><strong>{item.name}</strong><small>{money(item.price)}</small>
              <div className="street-quantity"><button onClick={() => changeQuantity(item.id, Math.max(1, item.quantity - 1))} aria-label={`Decrease ${item.name} quantity`}>−</button><span>{item.quantity}</span>
                <button onClick={() => changeQuantity(item.id, item.quantity + 1)} aria-label={`Increase ${item.name} quantity`}>+</button></div>
            </div>
            <button className="street-remove-button" onClick={() => removeFromCart(item.id)}>Remove</button>
          </article>)}</div>
          <div className="street-cart-total"><span>Subtotal</span><strong>{money(cartTotal)}</strong></div>
          <p className="street-demo-note">Free demo delivery. No payment is collected.</p>
          <button className="street-primary-button" onClick={checkout}>Place demo order</button>
        </> : <div className="street-drawer-empty"><p>Your cart is empty.</p><button className="street-primary-button" onClick={() => { setDrawer(''); shopNow() }}>Shop the drop</button></div>
          : savedProducts.length ? <div className="street-drawer-items">{savedProducts.map((product) => <article className="street-cart-row" key={product.id}>
            <button className="street-cart-photo" onClick={() => openProduct(product)}><ProductPhoto product={product} /></button>
            <div className="street-cart-info"><strong>{product.name}</strong><small>{money(product.price)}</small><button className="street-drawer-view" onClick={() => openProduct(product)}>View product</button></div>
            <button className="street-remove-button" onClick={() => toggleSaved(product.id)}>Remove</button>
          </article>)}</div> : <div className="street-drawer-empty"><p>No saved products yet.</p><button className="street-primary-button" onClick={() => { setDrawer(''); shopNow() }}>Browse products</button></div>}
      </section>
    </div>}
  </div>
}
