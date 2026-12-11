<script setup>
import { TextAlignStart } from '@lucide/vue'

defineProps({ sections: { type: Array, required: true } })
const emit = defineEmits(['jump'])
</script>

<template>
  <ul>
    <li v-for="section in sections" :key="section.line">
      <button type="button" class="tree-button" @click="emit('jump', section)">
        <TextAlignStart aria-hidden="true" />
        <span>{{ section.title }}</span>
      </button>
      <OutlineTree v-if="section.children.length" class="tree-children" :sections="section.children"
        @jump="emit('jump', $event)" />
    </li>
  </ul>
</template>
