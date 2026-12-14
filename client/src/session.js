import { reactive } from 'vue'
import { AuthRequiredError, getSession, logout } from './serverApi.js'

// Who is signed in, and the sign-in dialog every page shares.
export const session = reactive({
  state: 'loading', // loading, signed-out, ready or error
  username: '',
  error: '',
  loginOpen: false,
  loginNotice: '',
  // Set just before the page reloads on purpose, so the unsaved-changes prompt stays quiet.
  discarding: false,
})

let afterLogin = null
let unsavedCheck = () => false

/** The editor registers how to tell whether it has unsaved changes; returns the function that unregisters it. */
export function trackUnsaved(check) {
  unsavedCheck = check
  return () => {
    if (unsavedCheck === check) unsavedCheck = () => false
  }
}

export async function startSession() {
  try {
    const user = await getSession()
    if (user) {
      session.username = user.username
      session.state = 'ready'
    } else {
      session.state = 'signed-out'
      requireLogin(null)
    }
  } catch (error) {
    session.state = 'error'
    session.error = 'Could not reach HomeTeX: ' + error.message
  }
}

/** Open the sign-in dialog; once someone signs in, run retry (the action the expired session interrupted). */
export function requireLogin(retry, notice = '') {
  afterLogin = retry
  session.loginNotice = notice
  session.loginOpen = true
}

export function signedIn(user) {
  session.loginOpen = false
  // Someone else signed in after the session ended: never show or send them the previous account's work.
  if (session.username && session.username !== user.username) {
    reloadAt(window.location.pathname)
    return
  }
  session.username = user.username
  session.state = 'ready'
  const retry = afterLogin
  afterLogin = null
  retry?.()
}

/** Sign out and return to the home page. Returns an error message if signing out failed. */
export async function signOut() {
  if (unsavedCheck() && !window.confirm('You have unsaved changes. Sign out anyway?')) return ''
  try {
    await logout()
  } catch (error) {
    if (!(error instanceof AuthRequiredError)) return 'Sign out failed: ' + error.message
  }
  reloadAt('/')
  return ''
}

function reloadAt(path) {
  session.discarding = true
  window.location.assign(path)
}
