import { adminHeaders } from './adminApi.js'

const gmailAddressPattern = /^[A-Z0-9][A-Z0-9.!#$%&'*+/=?^_`{|}~-]{0,62}[A-Z0-9]@gmail\.com$/i

export function validateGmailRecipient(value) {
  const recipient = String(value || '').trim()
  if (recipient.length > 254 || recipient.includes('..') || !gmailAddressPattern.test(recipient)) {
    return 'Enter a valid Gmail address, such as name@gmail.com.'
  }
  return ''
}

export async function sendManualRecipientTestEmail({ apiUrl, recipient, accessToken, fetchImpl = fetch }) {
  const addressError = validateGmailRecipient(recipient)
  if (addressError) throw new Error(addressError)
  if (!accessToken) throw new Error('Sign in as an admin before sending a test email.')

  const response = await fetchImpl(`${apiUrl}/api/admin/campaigns/manual-test-email`, {
    method: 'POST',
    headers: adminHeaders(accessToken, { 'Content-Type': 'application/json' }),
    body: JSON.stringify({ recipient: recipient.trim() }),
  })
  const result = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(result.detail || 'Manual test email request failed.')
  }
  return result
}
