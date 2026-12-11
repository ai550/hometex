<script setup>
import { Monitor, Moon, Sun } from '@lucide/vue'
import { computed, ref } from 'vue'
import ActionDropdown from './ActionDropdown.vue'

const options = [
  { action: 'light', label: 'Light', icon: Sun },
  { action: 'dark', label: 'Dark', icon: Moon },
  { action: 'system', label: 'System', icon: Monitor },
]
const root = document.documentElement
const theme = ref(root.dataset.theme || 'system')
const current = computed(() => options.find(option => option.action === theme.value))

function selectTheme(choice) {
  theme.value = choice
  if (choice === 'system') delete root.dataset.theme
  else root.dataset.theme = choice

  try {
    localStorage.setItem('hometex-theme', choice)
  } catch {
    // The current page can still use the chosen theme when storage is unavailable.
  }
}
</script>

<template>
  <ActionDropdown id="theme-options" :label="'Theme: ' + current.label" options-label="Theme"
    button-class="icon-button theme-button" :options="options" :selected-action="theme" @select="selectTheme">
    <component :is="current.icon" aria-hidden="true" />
  </ActionDropdown>
</template>
