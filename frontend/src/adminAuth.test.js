import test from 'node:test'
import assert from 'node:assert/strict'
import { signInAdmin } from './adminAuth.js'

test('admin sign in posts credentials only to backend and returns an admin token', async () => {
  let request
  const result = await signInAdmin({
    apiUrl: 'http://localhost:8000',
    email: 'admin@example.test',
    password: 'dummy-test-password',
    fetchImpl: async (url, options) => {
      request = { url, options }
      return {
        ok: true,
        json: async () => ({ access_token: 'test-token', user: { role: 'admin' } }),
      }
    },
  })

  assert.equal(request.url, 'http://localhost:8000/api/admin/auth/login')
  assert.equal(request.options.method, 'POST')
  assert.deepEqual(JSON.parse(request.options.body), {
    email: 'admin@example.test', password: 'dummy-test-password',
  })
  assert.equal(result.access_token, 'test-token')
})

test('customer account cannot open the admin dashboard', async () => {
  await assert.rejects(
    signInAdmin({
      apiUrl: 'http://localhost:8000', email: 'customer@example.test', password: 'dummy-test-password',
      fetchImpl: async () => ({
        ok: true,
        json: async () => ({ access_token: 'customer-token', user: { role: 'customer' } }),
      }),
    }),
    /does not have admin permissions/,
  )
})

test('login failures show the backend authentication message', async () => {
  await assert.rejects(
    signInAdmin({
      apiUrl: 'http://localhost:8000', email: 'admin@example.test', password: 'wrong-test-password',
      fetchImpl: async () => ({
        ok: false,
        json: async () => ({ detail: 'Password is incorrect.' }),
      }),
    }),
    /Password is incorrect/,
  )
})

test('backend connection failures show a clear message', async () => {
  await assert.rejects(
    signInAdmin({
      apiUrl: 'http://localhost:8000', email: 'admin@example.test', password: 'dummy-test-password',
      fetchImpl: async () => { throw new TypeError('Failed to fetch') },
    }),
    /Backend is not reachable/,
  )
})

test('missing admin account message is shown clearly', async () => {
  await assert.rejects(
    signInAdmin({
      apiUrl: 'http://localhost:8000', email: 'missing@example.test', password: 'dummy-test-password',
      fetchImpl: async () => ({
        ok: false,
        json: async () => ({ detail: 'Admin account not found. Run backend/reset_admin.py to create it.' }),
      }),
    }),
    /Admin account not found/,
  )
})
