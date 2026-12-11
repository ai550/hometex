<script setup>
import { Check } from '@lucide/vue'
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps({
  id: { type: String, required: true },
  label: { type: String, required: true },
  optionsLabel: { type: String, required: true },
  buttonClass: { type: String, required: true },
  options: { type: Array, required: true },
  selectedAction: { type: String, default: '' },
  busy: Boolean,
})
const emit = defineEmits(['select'])
const menu = ref(null)
const trigger = ref(null)
const choices = ref(null)
const open = ref(false)

async function toggle() {
  if (props.busy) return
  open.value = !open.value
  if (open.value) {
    await nextTick()
    const selected = choices.value.querySelector('button[aria-pressed="true"]')
    const first = selected ?? choices.value.querySelector('button:not(:disabled)')
    first?.focus()
  }
}

function dismiss() {
  if (!open.value) return
  trigger.value.focus()
  open.value = false
}

function select(action) {
  dismiss()
  emit('select', action)
}

function closeOutside(event) {
  if (!menu.value?.contains(event.target)) open.value = false
}

function closeOnBlur(event) {
  if (!event.currentTarget.contains(event.relatedTarget)) open.value = false
}

onMounted(() => document.addEventListener('pointerdown', closeOutside))
onBeforeUnmount(() => document.removeEventListener('pointerdown', closeOutside))
</script>

<template>
  <div ref="menu" class="action-dropdown" @keydown.esc.stop="dismiss" @focusout="closeOnBlur">
    <button ref="trigger" :class="buttonClass" type="button" :aria-controls="id" :aria-label="label" :title="label"
      :aria-expanded="open" :aria-disabled="busy || undefined" @click="toggle">
      <slot />
    </button>
    <div v-show="open" :id="id" ref="choices" class="action-options" role="group" :aria-label="optionsLabel">
      <button v-for="{ label: title, icon, action, disabled } in options" :key="title" type="button"
        :disabled="disabled" :aria-pressed="selectedAction ? action === selectedAction : undefined"
        @click="select(action)">
        <component :is="icon" aria-hidden="true" />
        {{ title }}
        <Check v-if="selectedAction && action === selectedAction" class="action-choice-check" aria-hidden="true" />
      </button>
    </div>
  </div>
</template>
