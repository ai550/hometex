<script setup>
import { nextTick, ref } from 'vue'

// Asks before something that cannot be undone. open() resolves to true when the person confirms.
const props = defineProps({
  id: { type: String, required: true },
})

const dialog = ref(null)
const cancelButton = ref(null)
const title = ref('')
const message = ref('')
const action = ref('')
let settle = null

async function open({ heading, text, confirm }) {
  title.value = heading
  message.value = text
  action.value = confirm
  dialog.value.showModal()
  await nextTick()
  cancelButton.value.focus()
  return new Promise((resolve) => { settle = resolve })
}

function finish(confirmed) {
  if (dialog.value.open) dialog.value.close()
  settle?.(confirmed)
  settle = null
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="create-dialog confirm-dialog" role="alertdialog" :aria-labelledby="props.id + '-title'"
    :aria-describedby="props.id + '-text'" @close="finish(false)">
    <h2 :id="props.id + '-title'">{{ title }}</h2>
    <p :id="props.id + '-text'">{{ message }}</p>
    <div class="dialog-actions">
      <button ref="cancelButton" class="outline-button" type="button" @click="finish(false)">Cancel</button>
      <button class="compile-button danger-button" type="button" @click="finish(true)">{{ action }}</button>
    </div>
  </dialog>
</template>
