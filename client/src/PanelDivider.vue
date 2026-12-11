<script setup>
import { ChevronLeft, ChevronRight } from '@lucide/vue'
import { computed } from 'vue'
import ResizeHandle from './ResizeHandle.vue'

const props = defineProps({
  panel: { type: String, required: true },
  resizeLabel: { type: String, required: true },
  side: { type: String, required: true },
  controls: { type: String, required: true },
  collapsed: Boolean,
  value: { type: Number, required: true },
  min: { type: Number, required: true },
  max: { type: Number, required: true },
  dragScale: { type: Function, required: true },
})
const emit = defineEmits(['resize', 'toggle'])
const toggleLabel = computed(() => (props.collapsed ? 'Expand ' : 'Collapse ') + props.panel)
const pointsLeft = computed(() => (props.side === 'left') !== props.collapsed)
</script>

<template>
  <div class="panel-divider">
    <template v-if="!collapsed">
      <ResizeHandle v-for="position in ['upper', 'lower']" :key="position" class="panel-divider-grip"
        :class="'panel-divider-grip-' + position" orientation="vertical" :label="resizeLabel + ' (' + position + ')'"
        :controls="controls" :value="value" :min="min" :max="max" :drag-scale="dragScale"
        @resize="emit('resize', $event)" />
    </template>
    <button type="button" class="panel-divider-toggle" :aria-label="toggleLabel" :title="toggleLabel"
      :aria-expanded="!collapsed" :aria-controls="controls"
      @click="emit('toggle')">
      <component :is="pointsLeft ? ChevronLeft : ChevronRight" aria-hidden="true" />
    </button>
  </div>
</template>
