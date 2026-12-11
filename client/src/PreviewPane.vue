<script setup>
defineProps({
  url: { type: String, default: '' },
  error: { type: String, default: '' },
  log: { type: String, default: '' },
  busy: Boolean,
  glow: Boolean,
})

const canEmbedPdf = navigator.pdfViewerEnabled !== false
</script>

<template>
  <section class="panel preview-pane" aria-labelledby="preview-title">
    <header class="panel-header preview-header" :class="{ 'compile-glow': glow }">
      <h2 id="preview-title">Preview</h2>
    </header>
    <p v-if="error" class="preview-message" role="alert">{{ error }}</p>
    <details v-if="log" class="compile-log" :open="!!error">
      <summary>Build log</summary>
      <pre>{{ log }}</pre>
    </details>
    <template v-if="url">
      <iframe v-if="canEmbedPdf" class="pdf-viewer" :src="url + '#view=FitH'" title="Compiled PDF"></iframe>
      <p v-else class="preview-message">
        This browser opens PDFs outside the editor. <a :href="url" download="hometex.pdf">Download PDF</a>
      </p>
    </template>
    <p v-else-if="!error" class="preview-message" role="status">{{ busy ? 'Compiling PDF…' : 'Click Compile to build the PDF.' }}</p>
  </section>
</template>
