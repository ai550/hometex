<script setup>
import { ChevronDown, Italic, Link, Omega, Redo2, Undo2 } from '@lucide/vue'
import { ref } from 'vue'
import { headingLevels, safeLink } from './latexEditing.js'

const props = defineProps({
  canUndo: Boolean,
  canRedo: Boolean,
  canDecreaseFont: Boolean,
  canIncreaseFont: Boolean,
  latex: Boolean,
  symbolsOpen: Boolean,
  heading: { type: String, default: '' },
  readSelection: { type: Function, required: true },
})
const emit = defineEmits(['undo', 'redo', 'heading', 'format', 'toggle-symbols', 'link', 'font-size'])

const symbolButton = ref(null)
const linkDialog = ref(null)
const linkUrl = ref('')
const linkText = ref('')
const linkError = ref('')

function openLink() {
  linkText.value = props.readSelection()
  linkUrl.value = ''
  linkError.value = ''
  linkDialog.value.showModal()
}

function insertLink() {
  const url = safeLink(linkUrl.value)
  if (!url) {
    linkError.value = 'Enter a complete web or email URL, such as https://example.com.'
    return
  }
  linkDialog.value.close()
  emit('link', { url, label: linkText.value.trim() || url })
}

defineExpose({ focusSymbolButton: () => symbolButton.value.focus() })
</script>

<template>
  <div class="editor-tools" role="group" aria-label="Editing tools">
    <button class="icon-button" type="button" title="Undo" aria-label="Undo" :disabled="!canUndo" @click="emit('undo')">
      <Undo2 aria-hidden="true" />
    </button>
    <button class="icon-button" type="button" title="Redo" aria-label="Redo" :disabled="!canRedo" @click="emit('redo')">
      <Redo2 aria-hidden="true" />
    </button>

    <label class="heading-control">
      <select aria-label="Section heading level" :disabled="!latex" :value="heading"
        @change="emit('heading', $event.target.value)">
        <option value="">Body text</option>
        <option v-for="level in headingLevels" :key="level.command" :value="level.command">{{ level.label }}</option>
      </select>
      <ChevronDown aria-hidden="true" />
    </label>

    <button class="icon-button" type="button" title="Bold" aria-label="Bold" :disabled="!latex" @click="emit('format', 'textbf')">
      <b aria-hidden="true">B</b>
    </button>
    <button class="icon-button" type="button" title="Italic" aria-label="Italic" :disabled="!latex" @click="emit('format', 'textit')">
      <Italic aria-hidden="true" />
    </button>
    <button ref="symbolButton" class="icon-button" type="button" title="Insert symbol" aria-label="Insert symbol"
      aria-controls="symbols-drawer" :aria-expanded="symbolsOpen" :disabled="!latex" @click="emit('toggle-symbols')">
      <Omega aria-hidden="true" />
    </button>
    <button class="icon-button" type="button" title="Insert link" aria-label="Insert link" aria-haspopup="dialog"
      :disabled="!latex" @click="openLink">
      <Link aria-hidden="true" />
    </button>
    <div class="font-size-controls" role="group" aria-label="Editor font size">
      <button class="icon-button font-size-decrease" type="button" title="Decrease editor font size (⌘⇧−)" aria-label="Decrease editor font size"
        aria-keyshortcuts="Meta+Shift+-" :disabled="!canDecreaseFont" @click="emit('font-size', -1)">
        A
      </button>
      <button class="icon-button font-size-increase" type="button" title="Increase editor font size (⌘⇧+)" aria-label="Increase editor font size"
        aria-keyshortcuts="Meta+Shift+=" :disabled="!canIncreaseFont" @click="emit('font-size', 1)">
        A
      </button>
    </div>

    <dialog ref="linkDialog" class="create-dialog link-dialog" aria-labelledby="link-title"
      @keydown.ctrl.enter.stop @keydown.meta.enter.stop>
      <form @submit.prevent="insertLink">
        <h2 id="link-title">Insert link</h2>
        <label for="link-text">Link text</label>
        <input id="link-text" v-model="linkText" placeholder="Use the URL as link text" />
        <label for="link-url">URL</label>
        <input id="link-url" v-model="linkUrl" type="text" inputmode="url" placeholder="https://example.com"
          autofocus :aria-invalid="!!linkError" :aria-describedby="linkError ? 'link-error' : undefined" />
        <p v-if="linkError" id="link-error" role="alert">{{ linkError }}</p>
        <div class="dialog-actions">
          <button class="outline-button" type="button" @click="linkDialog.close()">Cancel</button>
          <button class="compile-button" type="submit">Insert</button>
        </div>
      </form>
    </dialog>
  </div>
</template>
