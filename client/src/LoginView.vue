<script setup>
import { nextTick, ref, watch } from 'vue'
import { login } from './serverApi.js'

const props = defineProps({
  open: { type: Boolean, default: false },
  notice: { type: String, default: '' },
})
const emit = defineEmits(['signed-in'])

const dialog = ref(null)
const usernameInput = ref(null)
const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)

watch(() => props.open, async (open) => {
  await nextTick()
  if (open && !dialog.value.open) {
    error.value = ''
    password.value = ''
    dialog.value.showModal()
    usernameInput.value.focus()
  } else if (!open && dialog.value.open) {
    dialog.value.close()
  }
}, { immediate: true })

async function submit() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const user = await login(username.value, password.value)
    password.value = ''
    emit('signed-in', user)
  } catch (failure) {
    error.value = failure.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <dialog ref="dialog" class="create-dialog login-dialog" aria-labelledby="login-title" @cancel.prevent>
    <form @submit.prevent="submit">
      <div class="wordmark login-wordmark">HomeTeX</div>
      <h2 id="login-title">Sign in</h2>
      <p v-if="notice" class="login-notice">{{ notice }}</p>
      <label for="login-username">Username</label>
      <input id="login-username" ref="usernameInput" v-model="username" autocomplete="username" autocapitalize="none"
        spellcheck="false" required maxlength="150" />
      <label for="login-password">Password</label>
      <input id="login-password" v-model="password" type="password" autocomplete="current-password" required
        maxlength="4096" :aria-invalid="!!error" :aria-describedby="error ? 'login-error' : undefined" />
      <p v-if="error" id="login-error" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button class="compile-button" type="submit" :disabled="busy">{{ busy ? 'Signing in…' : 'Sign in' }}</button>
      </div>
    </form>
  </dialog>
</template>
