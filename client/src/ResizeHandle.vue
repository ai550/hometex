<script setup>
import { Ellipsis } from '@lucide/vue'
import { computed } from 'vue'

const props = defineProps({
  label: { type: String, required: true },
  controls: { type: String, required: true },
  value: { type: Number, required: true },
  min: { type: Number, required: true },
  max: { type: Number, required: true },
  orientation: { type: String, default: 'horizontal' },
  dragScale: { type: Function, default: () => 1 },
})
const emit = defineEmits(['resize'])
const vertical = computed(() => props.orientation === 'vertical')

function resize(value) {
  emit('resize', Math.max(props.min, Math.min(props.max, value)))
}

function startDrag(event) {
  if (event.button !== 0) return
  const handle = event.currentTarget
  const { pointerId } = event
  const coordinate = vertical.value ? 'clientX' : 'clientY'
  const start = event[coordinate]
  const initial = props.value
  const scale = props.dragScale() * (vertical.value ? 1 : -1)
  handle.setPointerCapture(pointerId)
  handle.dataset.dragging = ''

  function move(event) {
    resize(initial + (event[coordinate] - start) * scale)
  }

  handle.addEventListener('pointermove', move)
  handle.addEventListener('lostpointercapture', () => {
    delete handle.dataset.dragging
    handle.removeEventListener('pointermove', move)
  }, { once: true })
}

function onKey(event) {
  const increase = vertical.value ? 'ArrowRight' : 'ArrowUp'
  const decrease = vertical.value ? 'ArrowLeft' : 'ArrowDown'
  const step = vertical.value ? 2 : 16
  const next = {
    [increase]: props.value + step,
    [decrease]: props.value - step,
    Home: props.min,
    End: props.max,
  }[event.key]
  if (next === undefined) return
  event.preventDefault()
  resize(next)
}
</script>

<template>
  <div class="resize-handle" tabindex="0" role="separator" :aria-orientation="orientation"
    :aria-label="label" :title="label" :aria-controls="controls"
    :aria-valuenow="Math.round(value)" :aria-valuemin="min" :aria-valuemax="max"
    :aria-valuetext="Math.round(value) + (vertical ? ' percent' : ' pixels')"
    @pointerdown="startDrag" @keydown="onKey">
    <Ellipsis aria-hidden="true" />
  </div>
</template>
