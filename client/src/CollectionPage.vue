<script setup>
import { ChevronRight, FileText, Folder, LayoutGrid, List, LogOut, MoreHorizontal, Pencil, Plus, Trash2 } from '@lucide/vue'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import ActionDropdown from './ActionDropdown.vue'
import ConfirmDialog from './ConfirmDialog.vue'
import NameDialog from './NameDialog.vue'
import ThemeMenu from './ThemeMenu.vue'
import {
  AuthRequiredError, createProject, createWorkspace, deleteProject, deleteWorkspace, getWorkspace, listWorkspaces,
  renameProject, renameWorkspace,
} from './serverApi.js'
import { requireLogin, session, signOut } from './session.js'

// The home page (kind "workspace": the account's workspaces) and a workspace page (kind "project": its projects).
const props = defineProps({
  kind: { type: String, required: true },
  workspaceId: { type: String, default: '' },
})

const router = useRouter()
const isHome = computed(() => props.kind === 'workspace')
const noun = computed(() => (isHome.value ? 'workspace' : 'project'))
const Noun = computed(() => (isHome.value ? 'Workspace' : 'Project'))
const items = ref([])
const workspace = ref(null)
const loaded = ref(false)
const missing = ref(false)
const error = ref('')
const notice = ref('')
const nameDialog = ref(null)
const confirmDialog = ref(null)
const viewKey = 'hometex-collection-view'
const view = ref(localStorage.getItem(viewKey) === 'list' ? 'list' : 'grid')
const title = computed(() => (isHome.value ? 'Workspaces' : workspace.value?.name || 'Workspace'))
const itemActions = [
  { label: 'Rename', icon: Pencil, action: 'rename' },
  { label: 'Delete', icon: Trash2, action: 'delete' },
]
let dialogAction = null

onMounted(load)

function setView(next) {
  view.value = next
  localStorage.setItem(viewKey, next)
}

function setTitle() {
  document.title = (isHome.value ? 'Workspaces' : title.value) + ' · HomeTeX'
}

async function load() {
  error.value = ''
  try {
    if (isHome.value) {
      items.value = await listWorkspaces()
    } else {
      const detail = await getWorkspace(props.workspaceId)
      workspace.value = detail.workspace
      items.value = detail.projects
    }
    loaded.value = true
    setTitle()
  } catch (failure) {
    if (failure instanceof AuthRequiredError) requireLogin(load)
    else if (failure.status === 404) missing.value = true
    else error.value = `Could not load ${isHome.value ? 'your workspaces' : 'this workspace'}: ${failure.message}`
  }
}

function link(item) {
  return isHome.value ? { name: 'workspace', params: { id: item.id } } : { name: 'project', params: { id: item.id } }
}

const relative = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' })
const units = [['year', 31536000], ['month', 2592000], ['week', 604800], ['day', 86400], ['hour', 3600], ['minute', 60]]

function updated(iso) {
  const seconds = (new Date(iso).getTime() - Date.now()) / 1000
  const [unit, size] = units.find(([, length]) => Math.abs(seconds) >= length) || ['second', 1]
  return 'Updated ' + (unit === 'second' ? 'just now' : relative.format(Math.round(seconds / size), unit))
}

function meta(item) {
  if (!isHome.value) return updated(item.updatedAt)
  const count = item.projectCount === 1 ? '1 project' : `${item.projectCount} projects`
  return `${count} · ${updated(item.updatedAt)}`
}

function openCreate() {
  dialogAction = { type: 'create' }
  nameDialog.value.open({ heading: `New ${noun.value}`, action: 'Create' })
}

function openRename(item) {
  dialogAction = { type: 'rename', item }
  nameDialog.value.open({ heading: `Rename ${noun.value}`, action: 'Rename', value: item.name })
}

async function submitName(name) {
  const { type, item } = dialogAction
  try {
    if (type === 'create') {
      const created = isHome.value ? await createWorkspace(name) : await createProject(props.workspaceId, name)
      nameDialog.value.close()
      await router.push(link(created))
    } else {
      const renamed = isHome.value ? await renameWorkspace(item.id, name) : await renameProject(item.id, name)
      Object.assign(item, { name: renamed.name })
      items.value.sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }) || a.id - b.id)
      nameDialog.value.close()
      notice.value = `Renamed to ${renamed.name}.`
    }
  } catch (failure) {
    if (failure instanceof AuthRequiredError) {
      nameDialog.value.close()
      requireLogin(() => (type === 'create' ? openCreate() : openRename(item)), 'Your session ended. Sign in again to continue.')
    } else {
      nameDialog.value.fail(failure.message)
    }
  }
}

async function remove(item) {
  const contents = isHome.value
    ? item.projectCount === 1 ? ' and its project' : item.projectCount ? ` and its ${item.projectCount} projects` : ''
    : ' and all its files'
  const confirmed = await confirmDialog.value.open({
    heading: `Delete ${noun.value}?`,
    text: `Delete the ${noun.value} “${item.name}”${contents}? This cannot be undone.`,
    confirm: 'Delete',
  })
  if (!confirmed) return
  try {
    await (isHome.value ? deleteWorkspace(item.id) : deleteProject(item.id))
    items.value = items.value.filter((entry) => entry !== item)
    notice.value = `Deleted ${item.name}.`
  } catch (failure) {
    if (failure instanceof AuthRequiredError) requireLogin(() => remove(item), 'Your session ended. Sign in again to continue.')
    else if (failure.status === 404) items.value = items.value.filter((entry) => entry !== item)
    else error.value = `Could not delete ${item.name}: ${failure.message}`
  }
}

function onItemAction(item, action) {
  if (action === 'rename') openRename(item)
  else remove(item)
}

async function onSignOut() {
  error.value = await signOut()
}
</script>

<template>
  <div class="app page">
    <header class="topbar">
      <RouterLink class="wordmark" to="/">HomeTeX</RouterLink>
      <span class="topbar-rule"></span>
      <nav class="breadcrumbs" aria-label="Breadcrumb">
        <template v-if="!isHome">
          <RouterLink class="crumb" to="/">Workspaces</RouterLink>
          <ChevronRight aria-hidden="true" />
        </template>
        <span class="crumb current-crumb" aria-current="page">{{ title }}</span>
      </nav>
      <div class="top-actions">
        <ThemeMenu />
        <button class="icon-button sign-out-button" type="button" :aria-label="'Sign out ' + session.username"
          :title="'Sign out ' + session.username" @click="onSignOut">
          <LogOut aria-hidden="true" />
        </button>
      </div>
    </header>

    <main class="collection">
      <div v-if="missing" class="collection-empty">
        <h1>This workspace no longer exists.</h1>
        <RouterLink class="outline-button link-button" to="/">Back to workspaces</RouterLink>
      </div>
      <template v-else>
        <div class="collection-header">
          <h1>{{ title }}</h1>
          <div class="collection-controls">
            <div class="view-toggle" role="group" aria-label="View">
              <button class="icon-button" type="button" :aria-pressed="view === 'grid'" aria-label="Grid view"
                title="Grid view" @click="setView('grid')">
                <LayoutGrid aria-hidden="true" />
              </button>
              <button class="icon-button" type="button" :aria-pressed="view === 'list'" aria-label="List view"
                title="List view" @click="setView('list')">
                <List aria-hidden="true" />
              </button>
            </div>
            <button class="compile-button create-button" type="button" :disabled="!loaded" @click="openCreate">
              <Plus aria-hidden="true" />
              New {{ noun }}
            </button>
          </div>
        </div>
        <p v-if="error" class="collection-error" role="alert">{{ error }}</p>
        <p class="sr-only" role="status">{{ notice }}</p>

        <div v-if="loaded && !items.length" class="collection-empty">
          <h2>No {{ noun }}s yet</h2>
          <p>{{ isHome ? 'A workspace holds related projects, such as the chapters and papers of a thesis.'
            : 'A project is one TeX document with its files.' }}</p>
          <button class="compile-button create-button" type="button" @click="openCreate">
            <Plus aria-hidden="true" />
            Create {{ noun }}
          </button>
        </div>
        <ul v-else class="collection-items" :data-view="view" :aria-label="title" :aria-busy="!loaded">
          <li v-for="item in items" :key="item.id" class="collection-item">
            <component :is="isHome ? Folder : FileText" class="collection-icon" aria-hidden="true" />
            <div class="collection-text">
              <RouterLink class="collection-link" :to="link(item)">{{ item.name }}</RouterLink>
              <span class="collection-meta">{{ meta(item) }}</span>
            </div>
            <ActionDropdown :id="`${noun}-${item.id}-actions`" class="collection-actions"
              :label="`${Noun} actions for ${item.name}`" :options-label="`${Noun} actions`"
              button-class="icon-button collection-actions-button" :options="itemActions"
              @select="onItemAction(item, $event)">
              <MoreHorizontal aria-hidden="true" />
            </ActionDropdown>
          </li>
        </ul>
      </template>
    </main>

    <NameDialog id="name-dialog" ref="nameDialog" :placeholder="isHome ? 'Thesis' : 'Chapter 1'" @submit="submitName" />
    <ConfirmDialog id="confirm-dialog" ref="confirmDialog" />
  </div>
</template>
