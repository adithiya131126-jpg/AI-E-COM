import test from 'node:test'
import assert from 'node:assert/strict'
import { adminHeaders, discoverAdminAccess, LOCAL_ADMIN_ACCESS } from './adminApi.js'

test('local access mode is discovered without asking for admin credentials', async () => {
  let request
  const mode = await discoverAdminAccess({
    apiUrl: 'http://localhost:8000',
    fetchImpl: async (url) => {
      request = url
      return { ok: true, json: async () => ({ local_admin: true }) }
    },
  })

  assert.equal(request, 'http://localhost:8000/api/admin/access-mode')
  assert.equal(mode, LOCAL_ADMIN_ACCESS)
  assert.deepEqual(adminHeaders(mode), {})
})

test('production access mode keeps the admin sign-in flow', async () => {
  const mode = await discoverAdminAccess({
    apiUrl: 'https://shop.example.test',
    fetchImpl: async () => ({ ok: true, json: async () => ({ local_admin: false }) }),
  })
  assert.equal(mode, '')
  assert.deepEqual(adminHeaders('signed-token'), { Authorization: 'Bearer signed-token' })
})
