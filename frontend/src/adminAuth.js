export async function signInAdmin({ apiUrl, email, password, fetchImpl = fetch }) {
  let response
  try {
    response = await fetchImpl(`${apiUrl}/api/admin/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    })
  } catch {
    throw new Error('Backend is not reachable. Start the backend and try again.')
  }
  const result = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(result.detail || 'Admin sign in failed.')
  if (result.user?.role !== 'admin') throw new Error('This account does not have admin permissions.')
  return result
}
