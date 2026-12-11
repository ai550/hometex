<script setup>
import { X } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import ResizeHandle from './ResizeHandle.vue'
import { symbolGroups } from './latexEditing.js'

defineProps({
  open: Boolean,
  height: { type: Number, required: true },
  minHeight: { type: Number, required: true },
  maxHeight: { type: Number, required: true },
})
const emit = defineEmits(['close', 'insert', 'resize'])
const drawer = ref(null)
const symbolList = ref(null)
const category = ref('Greek')
const symbols = computed(() => symbolGroups[category.value])

watch(category, () => { symbolList.value.scrollTop = 0 }, { flush: 'post' })

function focusCategory() {
  drawer.value.querySelector('[aria-pressed="true"]')?.focus()
}

defineExpose({ focusCategory })
</script>

<template>
  <Transition name="symbol-drawer">
    <section v-show="open" ref="drawer" id="symbols-drawer" class="symbol-drawer" aria-labelledby="symbol-title"
      :style="{ '--symbol-height': height + 'px' }"
      :inert="!open" @keydown.esc.stop.prevent="emit('close')">
      <ResizeHandle label="Resize symbol drawer" controls="symbol-drawer-content"
        :value="height" :min="minHeight" :max="maxHeight" @resize="emit('resize', $event)" />
      <div class="symbol-drawer-clip">
        <div id="symbol-drawer-content" class="symbol-drawer-body">
          <header class="symbol-drawer-header">
            <h2 id="symbol-title">Insert symbol</h2>
            <button class="icon-button" type="button" aria-label="Close symbol drawer" title="Close symbol drawer"
              @click="emit('close')">
              <X aria-hidden="true" />
            </button>
          </header>
          <div class="symbol-categories" role="group" aria-label="Symbol category">
            <button v-for="group in Object.keys(symbolGroups)" :key="group" type="button"
              :aria-pressed="category === group" @click="category = group">{{ group }}</button>
          </div>
          <div ref="symbolList" class="symbol-list" role="group" :aria-label="category + ' symbols'">
            <button v-for="[glyph, command, , name] in symbols" :key="command ?? glyph" type="button"
              :aria-label="command ?? name" :title="command ? '\\' + command : name"
              @click="emit('insert', { glyph, command })">{{ glyph }}</button>
          </div>
        </div>
      </div>
    </section>
  </Transition>
</template>
