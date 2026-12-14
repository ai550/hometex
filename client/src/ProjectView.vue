<script setup>
import { ChevronDown, ChevronRight, ChevronUp, File, FilePlus, FileText, Folder, FolderOpen, FolderPlus, LogOut, Plus } from '@lucide/vue'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import ActionDropdown from './ActionDropdown.vue'
import CodeEditor from './CodeEditor.vue'
import ExportMenu from './ExportMenu.vue'
import ThemeMenu from './ThemeMenu.vue'
import ResizeHandle from './ResizeHandle.vue'
import OutlineTree from './OutlineTree.vue'
import PanelDivider from './PanelDivider.vue'
import PreviewPane from './PreviewPane.vue'
import { getOutline } from './preview.js'
import { AuthRequiredError, getProject, pdfObjectUrl, requestJson } from './serverApi.js'
import { assetFile, bibliographyFile, mainFile } from './sample.js'
import { requireLogin, session, signOut, trackUnsaved } from './session.js'

// The editor for one project.
const props = defineProps({
  id: { type: String, required: true },
})
const projectName = ref('')
const projectWorkspace = ref(null)
const projectMissing = ref(false)

const files = ref([mainFile, bibliographyFile, assetFile].map((file) => ({ ...file })))
const folders = ref([{ id: 'assets', name: 'Assets', expanded: false }])
const activeId = ref(mainFile.id)
const tabIds = ref([mainFile.id, bibliographyFile.id])
const activeFile = computed(() => files.value.find((file) => file.id === activeId.value))
const activeFolder = computed(() => folders.value.find((folder) => folder.id === activeFile.value.folderId))
const rootFiles = computed(() => files.value.filter((file) => !file.folderId))
const tabs = computed(() => tabIds.value.map((id) => files.value.find((file) => file.id === id)))
const activeTabIndex = computed(() => tabIds.value.indexOf(activeId.value))
const tabList = ref(null)
const tabTrack = ref(null)
const tabsBefore = ref(false)
const tabsAfter = ref(false)
const outline = computed(() => getOutline(files.value[0].source))

const pdfUrl = ref('')
const compileError = ref('')
const compileLog = ref('')
const compiling = ref(false)
const projectReady = ref(false)
const revision = ref(0)
const dirty = ref(false)
const saving = ref(false)
const saveNotice = ref('Loading project…')
const status = ref('')
const compileGlow = ref('')
const glowDuration = 1000
let compileVersion = 0
let glowTimer
let revealTimer

const editor = ref(null)
const workspace = ref(null)
const sidebar = ref(null)
const sidebarPanelsHeight = ref(0)
const outlineHeight = ref(null)
const outlineMinimized = ref(false)
const outlineMin = 98
const outlineMax = computed(() => Math.max(outlineMin, sidebarPanelsHeight.value - 98))
const visibleOutlineHeight = computed(() => Math.min(outlineMax.value,
  Math.max(outlineMin, outlineHeight.value ?? Math.round(sidebarPanelsHeight.value * .488))))
let sidebarObserver
const workspaceWidth = ref(0)
const viewportWidth = ref(window.innerWidth)
const filesCollapsed = ref(false)
const previewCollapsed = ref(false)
const filesWidth = ref(null)
const previewWidth = ref(null)
const defaultFilesWidth = computed(() => workspaceWidth.value
  ? Math.min(275, Math.max(171, viewportWidth.value * .142)) / workspaceWidth.value * 100
  : 14.2)
const minFilesWidth = computed(() => Math.min(11, defaultFilesWidth.value))
const defaultPreviewWidth = computed(() => 64.7 - defaultFilesWidth.value
  - (workspaceWidth.value ? 2000 / workspaceWidth.value : 0))
const maxPreviewWidth = computed(() => Math.max(55, defaultPreviewWidth.value))
const visibleFilesWidth = computed(() => filesWidth.value ?? defaultFilesWidth.value)
const visiblePreviewWidth = computed(() => Math.min(maxPreviewWidth.value, previewWidth.value ?? defaultPreviewWidth.value))
let workspaceObserver
const mobilePanel = ref('editor')
const createDialog = ref(null)
const nameInput = ref(null)
const createKind = ref('file')
const newName = ref('')
const createError = ref('')
const fileActions = [
  { label: 'New File', icon: FilePlus, action: 'file' },
  { label: 'New Folder', icon: FolderPlus, action: 'folder' },
]
let nextId = 1
let tabObserver
let untrackUnsaved

onMounted(() => {
  tabObserver = new ResizeObserver(updateTabOverflow)
  tabObserver.observe(tabList.value)
  tabObserver.observe(tabTrack.value)
  sidebarObserver = new ResizeObserver(updateSidebarHeight)
  sidebarObserver.observe(sidebar.value)
  updateSidebarHeight()
  workspaceObserver = new ResizeObserver(([entry]) => {
    workspaceWidth.value = entry.contentRect.width
    viewportWidth.value = window.innerWidth
  })
  workspaceObserver.observe(workspace.value)
  window.addEventListener('beforeunload', warnUnsaved)
  untrackUnsaved = trackUnsaved(() => dirty.value)
  loadProject()
})

onBeforeRouteLeave(() => !dirty.value || window.confirm('You have unsaved changes. Leave this project anyway?'))

onBeforeUnmount(() => {
  compileVersion++
  window.removeEventListener('beforeunload', warnUnsaved)
  untrackUnsaved?.()
  clearTimeout(glowTimer)
  clearTimeout(revealTimer)
  if (pdfUrl.value) URL.revokeObjectURL(pdfUrl.value)
  tabObserver?.disconnect()
  sidebarObserver?.disconnect()
  workspaceObserver?.disconnect()
})

watch(mobilePanel, (panel) => {
  if (panel === 'files') updateSidebarHeight()
}, { flush: 'post' })

function updateSidebarHeight() {
  const height = sidebar.value.clientHeight
  if (!height) return
  const gap = parseFloat(getComputedStyle(sidebar.value).getPropertyValue('--pane-gap'))
  sidebarPanelsHeight.value = Math.max(0, height - gap)
}

function updateTabOverflow() {
  const { scrollLeft, scrollWidth, clientWidth } = tabList.value
  tabsBefore.value = scrollLeft > 1
  tabsAfter.value = scrollWidth - clientWidth - scrollLeft > 1
}

function scrollTabs(event) {
  const strip = tabList.value
  if (!event.shiftKey || event.deltaX || !event.deltaY || strip.scrollWidth <= strip.clientWidth) return
  event.preventDefault()
  const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? strip.clientWidth : 1
  strip.scrollLeft += event.deltaY * unit
}

async function selectFile(id) {
  if (!tabIds.value.includes(id)) tabIds.value.push(id)
  activeId.value = id
  mobilePanel.value = 'editor'
  await nextTick()
  document.getElementById('tab-' + id)?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
}

function updateSource(id, source) {
  const file = files.value.find((item) => item.id === id)
  if (file && file.source !== source) {
    file.source = source
    markDirty()
  }
}

function markDirty() {
  dirty.value = true
  saveNotice.value = 'Unsaved changes'
}

function warnUnsaved(event) {
  if (dirty.value && !session.discarding) {
    event.preventDefault()
    event.returnValue = ''
  }
}

function snapshot() {
  return {
    revision: revision.value,
    files: files.value.map(({ id, name, source, folderId }) => ({ id, name, source, folderId })),
    folders: folders.value.map(({ id, name, expanded }) => ({ id, name, expanded })),
  }
}

async function onSignOut() {
  const failure = await signOut()
  if (failure) saveNotice.value = failure
}

async function loadProject() {
  try {
    const { name, workspace: owner, content: project } = await getProject(props.id)
    projectName.value = name
    projectWorkspace.value = owner
    document.title = name + ' · HomeTeX'
    if (project) {
      files.value = project.files
      folders.value = project.folders
      revision.value = project.revision
      tabIds.value = [mainFile.id, bibliographyFile.id].filter(id => project.files.some(file => file.id === id))
      nextId = 1 + Math.max(0, ...project.files.concat(project.folders).map(({ id }) =>
        Number(/^entry-(\d+)$/.exec(id)?.[1] || 0)))
    }
    projectReady.value = true
    saveNotice.value = project ? 'Saved on this server' : 'Sample project'
  } catch (error) {
    if (error instanceof AuthRequiredError) requireLogin(loadProject)
    else if (error.status === 404) {
      projectMissing.value = true
      saveNotice.value = 'This project no longer exists.'
    } else saveNotice.value = 'Could not load project: ' + error.message
  }
}

async function saveProject() {
  if (!projectReady.value || saving.value) return
  saving.value = true
  const submitted = JSON.stringify(snapshot())
  try {
    const saved = await requestJson(`/api/projects/${encodeURIComponent(props.id)}/content`, { method: 'PUT', body: submitted })
    const editedWhileSaving = JSON.stringify(snapshot()) !== submitted
    revision.value = saved.revision
    dirty.value = editedWhileSaving
    saveNotice.value = editedWhileSaving ? 'Unsaved changes' : 'Saved on this server'
  } catch (error) {
    if (error instanceof AuthRequiredError) {
      saveNotice.value = 'Unsaved changes'
      requireLogin(saveProject, 'Your session ended. Sign in again to save your changes.')
    } else {
      saveNotice.value = 'Save failed: ' + error.message
    }
  } finally {
    saving.value = false
  }
}

async function jumpToSection(section) {
  await selectFile(mainFile.id)
  editor.value.jumpTo(section.line, section.indent)
}

async function onTabKey(event) {
  const currentIndex = activeTabIndex.value
  const lastIndex = tabIds.value.length - 1
  const nextIndex = {
    ArrowLeft: currentIndex === 0 ? lastIndex : currentIndex - 1,
    ArrowRight: currentIndex === lastIndex ? 0 : currentIndex + 1,
    Home: 0,
    End: lastIndex,
  }[event.key]
  if (nextIndex === undefined) return
  event.preventDefault()
  await selectFile(tabIds.value[nextIndex])
  document.getElementById('tab-' + activeId.value).focus()
}

function editorResizeScale() {
  const { paddingLeft, paddingRight } = getComputedStyle(workspace.value)
  return 100 / (workspace.value.clientWidth - parseFloat(paddingLeft) - parseFloat(paddingRight))
}

function setCompileGlow(target) {
  clearTimeout(glowTimer)
  compileGlow.value = target
  glowTimer = setTimeout(() => { compileGlow.value = '' }, glowDuration)
}

function compile() {
  if (!projectReady.value || compiling.value) return
  mobilePanel.value = 'editor'
  status.value = ''
  setCompileGlow('tab')
  nextTick(() => document.getElementById('tab-' + mainFile.id)?.scrollIntoView({ block: 'nearest', inline: 'nearest' }))
  compileDocument(performance.now() + glowDuration)
}

async function compileDocument(revealAt) {
  const version = ++compileVersion
  clearTimeout(revealTimer)
  compileError.value = ''
  compileLog.value = ''
  compiling.value = true
  let result
  try {
    result = await requestJson('/api/compile', { method: 'POST', body: JSON.stringify(snapshot()) })
  } catch (error) {
    if (error instanceof AuthRequiredError) {
      compiling.value = false
      requireLogin(compile, 'Your session ended. Sign in again to compile.')
      return
    }
    result = { ok: false, log: error.message }
  }
  if (version !== compileVersion) return
  revealTimer = setTimeout(() => {
    compiling.value = false
    compileLog.value = result.log || ''
    if (!result.ok) {
      compileError.value = 'Build failed. See the log for details.'
    } else {
      try {
        const next = pdfObjectUrl(result.pdf)
        const previous = pdfUrl.value
        pdfUrl.value = next
        if (previous) URL.revokeObjectURL(previous)
        setCompileGlow('preview')
        status.value = 'Preview updated.'
      } catch (error) {
        compileError.value = 'Could not open the compiled PDF.'
        compileLog.value = error.message
      }
    }
    previewCollapsed.value = false
    mobilePanel.value = 'preview'
  }, Math.max(0, revealAt - performance.now()))
}

function downloadFile(url, filename) {
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
}

function downloadPdf() {
  if (pdfUrl.value) downloadFile(pdfUrl.value, files.value[0].name.replace(/\.tex$/i, '.pdf'))
}

function hasRootEntry(name) {
  return [...rootFiles.value, ...folders.value].some((item) => item.name.toLowerCase() === name.toLowerCase())
}

function onFileAction(action) {
  if (projectReady.value) openCreateDialog(action)
}

function openCreateDialog(kind) {
  createKind.value = kind
  newName.value = ''
  createError.value = ''
  createDialog.value.showModal()
  nameInput.value.focus()
}

function createEntry() {
  const name = newName.value.trim()
  const isFolder = createKind.value === 'folder'
  const finalName = isFolder || name.includes('.') ? name : name + '.tex'
  if (!/^[A-Za-z0-9][A-Za-z0-9 ._-]{0,79}$/.test(finalName) || finalName.endsWith('.')) {
    createError.value = 'Use up to 80 letters, numbers, spaces, dots, hyphens or underscores.'
    return
  }
  if (hasRootEntry(finalName)) {
    createError.value = 'That name is already in use.'
    return
  }

  const id = 'entry-' + nextId++
  if (isFolder) {
    folders.value.push({ id, name: finalName, expanded: false })
  } else {
    files.value.push({ id, name: finalName, source: '' })
    selectFile(id)
  }
  markDirty()
  createDialog.value.close()
}
</script>

<template>
  <div class="app" @keydown.ctrl.enter.prevent="compile" @keydown.meta.enter.prevent="compile"
    @keydown.ctrl.s.prevent="saveProject" @keydown.meta.s.prevent="saveProject">
    <header class="topbar editor-topbar" :class="{ 'topbar-with-folder': activeFolder }">
      <RouterLink class="wordmark" to="/">HomeTeX</RouterLink>
      <span class="topbar-rule"></span>
      <nav class="breadcrumbs" aria-label="Breadcrumb">
        <template v-if="projectWorkspace">
          <RouterLink class="crumb breadcrumb-project" :to="{ name: 'workspace', params: { id: projectWorkspace.id } }">
            {{ projectWorkspace.name }}
          </RouterLink>
          <ChevronRight class="breadcrumb-project" aria-hidden="true" />
          <span class="crumb">{{ projectName }}</span>
          <ChevronRight aria-hidden="true" />
        </template>
        <template v-if="activeFolder">
          <span>{{ activeFolder.name }}</span>
          <ChevronRight aria-hidden="true" />
        </template>
        <span v-if="!projectMissing" class="current-file" aria-current="page">{{ activeFile.name }}</span>
      </nav>
      <div class="top-actions">
        <button class="outline-button save-button" type="button" title="Save (Ctrl or ⌘ + S)" :disabled="!projectReady || saving" @click="saveProject">
          {{ saving ? 'Saving…' : 'Save' }}
        </button>
        <button class="compile-button" type="button" title="Compile (Ctrl or ⌘ + Enter)" :disabled="!projectReady || compiling" @click="compile">
          {{ compiling ? 'Building…' : 'Compile' }}
        </button>
        <span class="topbar-rule"></span>
        <ExportMenu :busy="!pdfUrl" @download-pdf="downloadPdf" />
        <ThemeMenu />
        <button class="icon-button sign-out-button" type="button" :aria-label="'Sign out ' + session.username"
          :title="'Sign out ' + session.username" @click="onSignOut">
          <LogOut aria-hidden="true" />
        </button>
      </div>
    </header>

    <nav class="compact-nav" aria-label="Workspace view">
      <button v-for="view in [{ id: 'files', label: 'Files' }, { id: 'editor', label: 'Editor' }, { id: 'preview', label: 'Preview' }]"
        :key="view.id" type="button" :aria-pressed="mobilePanel === view.id" @click="mobilePanel = view.id">
        {{ view.label }}
      </button>
      <button class="icon-button sign-out-button compact-sign-out" type="button"
        :aria-label="'Sign out ' + session.username" :title="'Sign out ' + session.username" @click="onSignOut">
        <LogOut aria-hidden="true" />
      </button>
    </nav>

    <main ref="workspace" class="workspace" :data-view="mobilePanel"
      :data-files-collapsed="filesCollapsed || undefined" :data-preview-collapsed="previewCollapsed || undefined"
      :style="{ '--files-width': visibleFilesWidth + '%', '--preview-width': visiblePreviewWidth + '%' }">
      <aside id="project-sidebar" ref="sidebar" class="sidebar" aria-label="Project files and outline"
        :style="{ '--outline-height': outlineMinimized ? 'min-content' : sidebarPanelsHeight ? visibleOutlineHeight + 'px' : '48.8%' }">
        <section class="panel files-pane" aria-labelledby="files-title">
          <header class="panel-header">
            <h2 id="files-title">Files</h2>
            <ActionDropdown id="file-options" class="file-actions" label="Add files or folders" options-label="File actions"
              button-class="icon-button file-actions-button" :options="fileActions" @select="onFileAction">
              <Plus aria-hidden="true" />
              <ChevronDown aria-hidden="true" />
            </ActionDropdown>
          </header>
          <p class="upload-error" :class="{ 'project-clean': !dirty }" role="status">{{ saveNotice }}</p>
          <ul class="file-list tree-list">
            <li v-for="file in rootFiles" :key="file.id">
              <button type="button" class="tree-button" :aria-current="activeId === file.id ? 'true' : undefined"
                @click="selectFile(file.id)">
                <File aria-hidden="true" />
                <span>{{ file.name }}</span>
              </button>
            </li>
            <li v-for="folder in folders" :key="folder.id">
              <button type="button" class="tree-button" :aria-expanded="folder.expanded"
                @click="folder.expanded = !folder.expanded">
                <component :is="folder.expanded ? FolderOpen : Folder" aria-hidden="true" />
                <span>{{ folder.name }}</span>
              </button>
              <ul v-if="folder.expanded" class="tree-children">
                <li v-for="file in files.filter((entry) => entry.folderId === folder.id)" :key="file.id">
                  <button type="button" class="tree-button" :aria-current="activeId === file.id ? 'true' : undefined"
                    @click="selectFile(file.id)">
                    <FileText aria-hidden="true" />
                    <span>{{ file.name }}</span>
                  </button>
                </li>
                <li v-if="!files.some((entry) => entry.folderId === folder.id)" class="no-files">Empty folder</li>
              </ul>
            </li>
          </ul>
        </section>

        <div class="sidebar-divider">
          <ResizeHandle v-if="!outlineMinimized" label="Resize outline" controls="outline-tree" :value="visibleOutlineHeight"
            :min="outlineMin" :max="outlineMax" @resize="outlineHeight = $event" />
        </div>

        <nav class="panel outline-pane" aria-label="Document outline">
          <header class="panel-header">
            <h2>Outline</h2>
            <button class="icon-button outline-toggle" type="button" aria-controls="outline-tree"
              :aria-expanded="!outlineMinimized" :aria-label="outlineMinimized ? 'Expand outline' : 'Minimize outline'"
              :title="outlineMinimized ? 'Expand outline' : 'Minimize outline'" @click="outlineMinimized = !outlineMinimized">
              <component :is="outlineMinimized ? ChevronUp : ChevronDown" aria-hidden="true" />
            </button>
          </header>
          <OutlineTree v-show="!outlineMinimized" id="outline-tree" class="outline-list tree-list" :sections="outline"
            @jump="jumpToSection" />
        </nav>
      </aside>

      <PanelDivider class="files-divider" side="left" panel="Files and Outline" resize-label="Resize Files and Outline"
        controls="project-sidebar" :collapsed="filesCollapsed" :value="visibleFilesWidth"
        :min="minFilesWidth" :max="26" :drag-scale="editorResizeScale"
        @resize="filesWidth = $event" @toggle="filesCollapsed = !filesCollapsed" />

      <section class="editor-pane" aria-label="LaTeX editor">
        <div v-show="!projectMissing" class="tab-strip" :data-fade-start="tabsBefore || undefined" :data-fade-end="tabsAfter || undefined">
          <div ref="tabList" class="tabs" role="tablist" aria-label="Open files"
            @keydown="onTabKey" @wheel="scrollTabs" @scroll.passive="updateTabOverflow">
            <div ref="tabTrack" class="tab-track" role="presentation">
              <button v-for="(file, index) in tabs" :id="'tab-' + file.id" :key="file.id" class="editor-tab" type="button"
                role="tab" aria-controls="source-panel" :aria-selected="file.id === activeId"
                :class="{ 'compile-glow': file.id === mainFile.id && compileGlow === 'tab' }"
                :style="{ zIndex: tabs.length - Math.abs(index - activeTabIndex) }"
                :tabindex="file.id === activeId ? 0 : -1" @click="selectFile(file.id)">
                <span class="editor-tab-shape" aria-hidden="true">
                  <svg v-for="side in ['start', 'end']" :key="side" class="editor-tab-shoulder"
                    :class="'editor-tab-shoulder-' + side" viewBox="0 0 28 39" preserveAspectRatio="none">
                    <path vector-effect="non-scaling-stroke" d="M0 39 H2 C9 39 12 34 14 25 L18 11 C20 3 23 .5 28 .5 H29 V39" />
                  </svg>
                </span>
                <component :is="file.id === 'main' ? File : FileText" class="editor-tab-icon" aria-hidden="true" />
                <span class="editor-tab-label">{{ file.name.toLowerCase() }}</span>
              </button>
            </div>
          </div>
        </div>

        <div id="source-panel" class="editor-frame" role="tabpanel" :aria-labelledby="'tab-' + activeId">
          <CodeEditor v-if="projectReady" ref="editor" :file="activeFile" @change="updateSource" />
          <p v-else-if="projectMissing" class="preview-message" role="alert">
            This project no longer exists. <RouterLink to="/">Back to workspaces</RouterLink>
          </p>
          <p v-else class="preview-message" role="status">{{ saveNotice }}</p>
        </div>
      </section>

      <PanelDivider class="preview-divider" side="right" panel="Preview" resize-label="Resize editor and preview"
        controls="pdf-preview" :collapsed="previewCollapsed" :value="100 - visiblePreviewWidth"
        :min="100 - maxPreviewWidth" :max="75" :drag-scale="editorResizeScale"
        @resize="previewWidth = 100 - $event" @toggle="previewCollapsed = !previewCollapsed" />

      <PreviewPane id="pdf-preview" :url="pdfUrl" :error="compileError" :log="compileLog" :busy="compiling" :glow="compileGlow === 'preview'" />
    </main>

    <dialog ref="createDialog" class="create-dialog" @keydown.ctrl.enter.stop @keydown.meta.enter.stop>
      <form @submit.prevent="createEntry">
        <h2>{{ createKind === 'file' ? 'New file' : 'New folder' }}</h2>
        <label for="entry-name">Name</label>
        <input id="entry-name" ref="nameInput" v-model="newName" :placeholder="createKind === 'file' ? 'notes.tex' : 'Figures'"
          :aria-invalid="!!createError" :aria-describedby="createError ? 'create-error' : undefined" maxlength="96" />
        <p v-if="createError" id="create-error" role="alert">{{ createError }}</p>
        <div class="dialog-actions">
          <button class="outline-button" type="button" @click="createDialog.close()">Cancel</button>
          <button class="compile-button" type="submit">Create</button>
        </div>
      </form>
    </dialog>
    <span class="sr-only" role="status">{{ status }}</span>
  </div>
</template>
