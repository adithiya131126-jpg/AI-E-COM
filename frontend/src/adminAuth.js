export async function signInAdmin({ apiUrl, email, password, fetchImpl = fetch }) {
  const response = await fetchImpl(`${apiUrl}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  const result = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(result.detail || 'Admin sign in failed.')
  if (result.user?.role !== 'admin') throw new Error('This account does not have admin permissions.')
  return result
}
