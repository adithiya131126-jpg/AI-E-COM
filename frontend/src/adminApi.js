export const LOCAL_ADMIN_ACCESS = 'local-development'

export async function discoverAdminAccess({ apiUrl, fetchImpl = fetch }) {
  const response = await fetchImpl(`${apiUrl}/api/admin/access-mode`)
  const result = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(result.detail || 'Could not check admin access mode.')
  return result.local_admin ? LOCAL_ADMIN_ACCESS : ''
}

export function adminHeaders(accessToken, extra = {}) {
  const headers = { ...extra }
  if (accessToken && accessToken !== LOCAL_ADMIN_ACCESS) {
    headers.Authorization = `Bearer ${accessToken}`
  }
  return headers
}
