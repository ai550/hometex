<script setup>
import { nextTick, ref } from 'vue'

// Asks for a workspace or project name. The parent saves it and reports a server error back with fail().
const props = defineProps({
  id: { type: String, required: true },
  placeholder: { type: String, default: '' },
})
const emit = defineEmits(['submit'])

const dialog = ref(null)
const input = ref(null)
const title = ref('')
const submitLabel = ref('')
const name = ref('')
const error = ref('')
const busy = ref(false)

async function open({ heading, action, value = '' }) {
  title.value = heading
  submitLabel.value = action
  name.value = value
  error.value = ''
  busy.value = false
  dialog.value.showModal()
  await nextTick()
  input.value.focus()
  input.value.select()
}

function close() {
  busy.value = false
  dialog.value.close()
}

function fail(message) {
  busy.value = false
  error.value = message
  input.value.focus()
}

function submit() {
  if (busy.value) return
  if (!name.value.trim()) {
    error.value = 'Enter a name.'
    return
  }
  busy.value = true
  error.value = ''
  emit('submit', name.value)
}

defineExpose({ open, close, fail })
</script>

<template>
  <dialog ref="dialog" class="create-dialog" :aria-labelledby="props.id + '-title'">
    <form @submit.prevent="submit">
      <h2 :id="props.id + '-title'">{{ title }}</h2>
      <label :for="props.id + '-name'">Name</label>
      <input :id="props.id + '-name'" ref="input" v-model="name" :placeholder="placeholder" maxlength="80"
        autocomplete="off" :aria-invalid="!!error" :aria-describedby="error ? props.id + '-error' : undefined" />
      <p v-if="error" :id="props.id + '-error'" role="alert">{{ error }}</p>
      <div class="dialog-actions">
        <button class="outline-button" type="button" @click="close">Cancel</button>
        <button class="compile-button" type="submit" :disabled="busy">{{ busy ? 'Saving…' : submitLabel }}</button>
      </div>
    </form>
  </dialog>
</template>
