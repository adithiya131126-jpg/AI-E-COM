import test from 'node:test'
import assert from 'node:assert/strict'
import { sendManualRecipientTestEmail, validateGmailRecipient } from './manualTestEmail.js'
import { LOCAL_ADMIN_ACCESS } from './adminApi.js'

test('accepts Gmail addresses and plus aliases', () => {
  assert.equal(validateGmailRecipient('client.name@gmail.com'), '')
  assert.equal(validateGmailRecipient('client+order@gmail.com'), '')
})

test('rejects malformed addresses and non-Gmail domains', () => {
  assert.match(validateGmailRecipient('not-an-email'), /valid Gmail address/)
  assert.match(validateGmailRecipient('client@example.com'), /valid Gmail address/)
  assert.match(validateGmailRecipient('client..name@gmail.com'), /valid Gmail address/)
})

test('posts exactly one entered recipient without requesting an admin key', async () => {
  let request
  const result = await sendManualRecipientTestEmail({
    apiUrl: 'http://localhost:8000',
    recipient: ' client+order@gmail.com ',
    accessToken: 'test-access-token',
    fetchImpl: async (url, options) => {
      request = { url, options }
      return { ok: true, json: async () => ({ status: 'sent' }) }
    },
  })

  assert.equal(request.url, 'http://localhost:8000/api/admin/campaigns/manual-test-email')
  assert.equal(request.options.method, 'POST')
  assert.deepEqual(request.options.headers, {
    'Content-Type': 'application/json',
    Authorization: 'Bearer test-access-token',
  })
  assert.deepEqual(JSON.parse(request.options.body), { recipient: 'client+order@gmail.com' })
  assert.deepEqual(result, { status: 'sent' })
})

test('local demo manual email sends without a browser bearer token', async () => {
  let requestOptions
  await sendManualRecipientTestEmail({
    apiUrl: 'http://localhost:8000',
    recipient: 'client@gmail.com',
    accessToken: LOCAL_ADMIN_ACCESS,
    fetchImpl: async (_url, options) => {
      requestOptions = options
      return { ok: true, json: async () => ({ status: 'sent' }) }
    },
  })
  assert.deepEqual(requestOptions.headers, { 'Content-Type': 'application/json' })
})

test('does not call the API when recipient validation fails', async () => {
  let calls = 0
  await assert.rejects(
    sendManualRecipientTestEmail({
      apiUrl: 'http://localhost:8000', recipient: 'client@example.net', accessToken: 'test-access-token',
      fetchImpl: async () => { calls += 1 },
    }),
    /valid Gmail address/,
  )
  assert.equal(calls, 0)
})

test('shows the backend SMTP failure detail to the admin', async () => {
  await assert.rejects(
    sendManualRecipientTestEmail({
      apiUrl: 'http://localhost:8000', recipient: 'client@gmail.com', accessToken: 'test-access-token',
      fetchImpl: async () => ({
        ok: false,
        json: async () => ({ detail: 'Gmail SMTP authentication error 535: credentials rejected.' }),
      }),
    }),
    /Gmail SMTP authentication error 535: credentials rejected/,
  )
})
