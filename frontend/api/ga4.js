// GA4 Measurement Protocol: the API secret never reaches the browser.
const SITE = 'https://medserviceprice-nu.vercel.app'
const PAGES = new Set(['/', '/search', '/doctors', '/map'])
const EVENTS = new Set(['page_view', 'user_engagement'])

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store')
  if (req.method !== 'POST') return res.status(405).end()
  if (req.headers.origin !== SITE) return res.status(403).end()
  if (!process.env.GA4_API_SECRET) return res.status(503).end()

  let data = req.body
  if (typeof data === 'string') {
    try { data = JSON.parse(data) } catch { return res.status(400).end() }
  }
  if (!data || typeof data !== 'object') return res.status(400).end()
  const { clientId, sessionId, page, event, engagementMs } = data
  if (typeof clientId !== 'string' || !/^\d{1,10}\.\d{1,10}$/.test(clientId) ||
      !Number.isSafeInteger(sessionId) || sessionId <= 0 ||
      !PAGES.has(page) || !EVENTS.has(event)) return res.status(400).end()
  if (event === 'user_engagement' && (!Number.isInteger(engagementMs) || engagementMs < 1000 || engagementMs > 15000)) {
    return res.status(400).end()
  }

  // Only fixed, public routes are accepted. Never forward inputs, query strings,
  // referrers, IP addresses, account identifiers or medical content.
  const payload = {
    client_id: clientId,
    consent: { ad_user_data: 'DENIED', ad_personalization: 'DENIED' },
    events: [{ name: event, params: {
      session_id: sessionId,
      page_location: SITE + page,
      page_title: 'MedServicePrice',
      ...(event === 'user_engagement' ? { engagement_time_msec: engagementMs } : {}),
    } }],
  }
  const url = new URL('https://www.google-analytics.com/mp/collect')
  url.searchParams.set('measurement_id', 'G-SFSD1FHN58')
  url.searchParams.set('api_secret', process.env.GA4_API_SECRET)
  try {
    const response = await fetch(url, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload), signal: AbortSignal.timeout(5000),
    })
    return res.status(response.ok ? 204 : 502).end()
  } catch { return res.status(502).end() }
}
