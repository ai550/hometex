<script setup>
import { defaultKeymap, history, historyKeymap, isolateHistory, redo, redoDepth, undo, undoDepth } from '@codemirror/commands'
import { Compartment, EditorSelection, EditorState } from '@codemirror/state'
import { EditorView, highlightActiveLine, highlightActiveLineGutter, keymap, lineNumbers } from '@codemirror/view'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import EditorToolbar from './EditorToolbar.vue'
import SymbolDrawer from './SymbolDrawer.vue'
import { commentStart, escapeLatexText, escapeLatexUrl, readHeading } from './latexEditing.js'
import { isLatexSource, sourceHighlighting } from './sourceHighlighting.js'
import { syntaxWarnings } from './syntaxWarnings.js'

const props = defineProps({ file: { type: Object, required: true } })
const emit = defineEmits(['change'])
const host = ref(null)
const toolbar = ref(null)
const symbolDrawer = ref(null)
const symbolsOpen = ref(false)
const canUndo = ref(false)
const canRedo = ref(false)
const currentHeading = ref('')
const fontSizeOffset = ref(0)
const minFontSizeOffset = -3
const maxFontSizeOffset = 9
const editable = computed(() => !props.file.asset)
const latex = computed(() => editable.value && isLatexSource(props.file.name))
const states = new Map()
const fontSize = new Compartment()
const fontThemes = new Map()
const availableEditorHeight = ref(0)
const drawerHeight = ref(168)
const drawerMin = 124
const drawerMax = computed(() => Math.max(drawerMin, availableEditorHeight.value - 110))
const visibleDrawerHeight = computed(() => Math.min(drawerHeight.value, drawerMax.value))
let frameObserver
let editor

function fontTheme(offset) {
  if (!fontThemes.has(offset)) {
    fontThemes.set(offset, EditorView.theme({
      '.cm-scroller': { fontSize: 'calc(clamp(13px, .9vw, 15.5px) + ' + offset + 'px)' },
    }))
  }
  return fontThemes.get(offset)
}

function getState(file) {
  const font = fontTheme(fontSizeOffset.value)
  const saved = states.get(file.id)
  if (saved) return saved.update({ effects: fontSize.reconfigure(font) }).state

  const outlineStart = file.source.indexOf('\\section*{Summary}')
  return EditorState.create({
    doc: file.source,
    selection: { anchor: Math.max(0, outlineStart) },
    extensions: [
      fontSize.of(font),
      lineNumbers(),
      highlightActiveLine(),
      highlightActiveLineGutter(),
      history(),
      keymap.of([...defaultKeymap, ...historyKeymap]),
      EditorView.lineWrapping,
      EditorView.contentAttributes.of({ 'aria-label': file.name + ' source', spellcheck: 'false' }),
      sourceHighlighting(file.name),
      isLatexSource(file.name) && !file.asset ? syntaxWarnings : [],
      EditorView.updateListener.of((update) => {
        if (update.docChanged) emit('change', file.id, update.state.doc.toString())
        if (update.docChanged || update.selectionSet) syncToolbar(update.state)
      }),
    ],
  })
}

onMounted(() => {
  editor = new EditorView({ state: getState(props.file), parent: host.value })
  syncToolbar()
  const frame = host.value.parentElement
  const tools = toolbar.value.$el
  function measureEditor() {
    availableEditorHeight.value = frame.clientHeight - tools.offsetHeight
  }
  measureEditor()
  frameObserver = new ResizeObserver(measureEditor)
  frameObserver.observe(frame)
  frameObserver.observe(tools)
})

watch(() => props.file.id, (_id, previousId) => {
  if (!editor) return
  states.set(previousId, editor.state)
  editor.setState(getState(props.file))
  if (!latex.value) symbolsOpen.value = false
  syncToolbar()
})

onBeforeUnmount(() => {
  frameObserver?.disconnect()
  editor?.destroy()
})

function changeFontSize(step) {
  const offset = Math.min(maxFontSizeOffset, Math.max(minFontSizeOffset, fontSizeOffset.value + step))
  if (offset === fontSizeOffset.value) return
  fontSizeOffset.value = offset
  editor.dispatch({ effects: fontSize.reconfigure(fontTheme(offset)) })
  // A measured layout read flushes the scheduled gutter update before the next paint.
  editor.lineBlockAtHeight(0)
}

function onFontSizeKeydown(event) {
  if (!event.metaKey || !event.shiftKey || event.altKey || event.ctrlKey || event.isComposing
    || event.target.closest('dialog')) return

  const increase = event.key === '+' || event.key === '='
  const decrease = event.key === '-' || event.key === '_'
  if (!increase && !decrease) return

  event.preventDefault()
  event.stopPropagation()
  changeFontSize(increase ? 1 : -1)
}

function syncToolbar(state = editor.state) {
  canUndo.value = undoDepth(state) > 0
  canRedo.value = redoDepth(state) > 0
  currentHeading.value = latex.value ? readHeading(state.doc.lineAt(state.selection.main.head).text)?.command ?? '' : ''
}

function runHistory(command) {
  command(editor)
  editor.focus()
}

function readSelection() {
  const { state } = editor
  const { from, to } = state.selection.main
  return state.sliceDoc(from, to)
}

function applyEdit(edit) {
  editor.dispatch({ ...edit, annotations: isolateHistory.of('full'), userEvent: 'input.format', scrollIntoView: true })
  editor.focus()
}

function toggleFormat(command) {
  const prefix = '\\' + command + '{'
  const { state } = editor
  applyEdit(state.changeByRange((range) => {
    const { from, to, anchor, head } = range
    const start = from - prefix.length
    if (start >= 0 && state.sliceDoc(start, from) === prefix && state.sliceDoc(to, to + 1) === '}') {
      return {
        changes: [{ from: start, to: from }, { from: to, to: to + 1 }],
        range: EditorSelection.range(anchor - prefix.length, head - prefix.length),
      }
    }

    return {
      changes: { from, to, insert: prefix + state.sliceDoc(from, to) + '}' },
      range: EditorSelection.range(anchor + prefix.length, head + prefix.length),
    }
  }))
}

function setHeading(level) {
  const { state } = editor
  const selection = state.selection.main
  const first = state.doc.lineAt(selection.from).number
  const last = state.doc.lineAt(selection.empty ? selection.to : selection.to - 1).number
  const prefix = '\\' + level + '*{'
  const changes = []
  let cursor

  for (let number = first; number <= last; number++) {
    const line = state.doc.line(number)
    const heading = readHeading(line.text)
    if (heading) {
      const start = line.from + heading.indent.length
      changes.push(level
        ? { from: start + 1, to: start + 1 + heading.command.length, insert: level }
        : { from: start, to: line.from + heading.title.end, insert: heading.title.text })
      continue
    }
    if (!level) continue

    const text = line.text.slice(0, commentStart(line.text)).trimEnd()
    const title = text.trimStart()
    if (!title && first !== last) continue
    if (/^\\(?:begin|end|documentclass|usepackage)\b/.test(title)) {
      if (first !== last) continue
      const before = /^\\end\b/.test(title)
      const at = before ? line.from : line.to
      const separator = before ? '' : '\n'
      changes.push({ from: at, insert: separator + prefix + '}' + (before ? '\n' : '') })
      cursor = at + separator.length + prefix.length
    } else {
      const from = line.from + text.length - title.length
      const to = line.from + text.length
      changes.push({ from, to, insert: prefix + title + '}' })
      if (selection.empty) cursor = from + prefix.length + Math.max(0, Math.min(selection.head - from, title.length))
    }
  }

  if (changes.length) applyEdit({ changes, selection: cursor === undefined ? undefined : { anchor: cursor } })
}

async function toggleSymbols() {
  if (symbolsOpen.value) {
    closeSymbols()
    return
  }
  symbolsOpen.value = true
  await nextTick()
  symbolDrawer.value.focusCategory()
}

function closeSymbols() {
  symbolsOpen.value = false
  toolbar.value.focusSymbolButton()
}

function insertSymbol({ glyph, command }) {
  applyEdit(editor.state.replaceSelection(command ? '\\ensuremath{\\' + command + '}' : glyph))
}

function insertLink({ url, label }) {
  const selection = readSelection()
  const text = label === selection ? selection : escapeLatexText(label)
  applyEdit(editor.state.replaceSelection('\\href{' + escapeLatexUrl(url) + '}{' + text + '}'))
}

function jumpTo(lineNumber, indent) {
  const line = editor.state.doc.line(lineNumber)
  editor.dispatch({
    selection: { anchor: line.from + indent },
    effects: EditorView.scrollIntoView(line.from, { y: 'center' }),
  })
  editor.focus()
}

defineExpose({ jumpTo })
</script>

<template>
  <EditorToolbar v-show="editable" ref="toolbar" :symbols-open="symbolsOpen" :can-undo="canUndo" :can-redo="canRedo" :latex="latex" :heading="currentHeading"
    :can-decrease-font="fontSizeOffset > minFontSizeOffset" :can-increase-font="fontSizeOffset < maxFontSizeOffset"
    :read-selection="readSelection" @undo="runHistory(undo)" @redo="runHistory(redo)" @heading="setHeading"
    @format="toggleFormat" @toggle-symbols="toggleSymbols" @link="insertLink" @font-size="changeFontSize"
    @keydown.capture="onFontSizeKeydown" />
  <div v-show="editable" ref="host" class="code-editor"
    @keydown.capture="onFontSizeKeydown"></div>
  <SymbolDrawer ref="symbolDrawer" :open="symbolsOpen" :height="visibleDrawerHeight" :min-height="drawerMin" :max-height="drawerMax"
    @resize="drawerHeight = $event" @close="closeSymbols" @insert="insertSymbol" />
</template>
