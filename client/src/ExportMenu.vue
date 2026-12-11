<script setup>
import { ChevronDown, Download, FileCode, FilePenLine, FileText, FileType } from '@lucide/vue'
import ActionDropdown from './ActionDropdown.vue'

defineProps({ busy: Boolean })
const emit = defineEmits(['download-pdf'])
const options = [
  { label: 'PDF', icon: FileType, action: 'pdf' },
  { label: 'DOCX', icon: FilePenLine, disabled: true },
  { label: 'MD', icon: FileText, disabled: true },
  { label: 'HTML', icon: FileCode, disabled: true },
]
</script>

<template>
  <ActionDropdown id="export-options" label="Export" options-label="Export formats" button-class="export-button"
    :options="options" :busy="busy" @select="emit('download-pdf')">
    <Download class="export-icon" aria-hidden="true" />
    <span class="export-label">Export</span>
    <ChevronDown class="export-caret" aria-hidden="true" />
  </ActionDropdown>
</template>
