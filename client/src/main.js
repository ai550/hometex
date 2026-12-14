import '@fontsource-variable/inter'
import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import CollectionPage from './CollectionPage.vue'
import ProjectView from './ProjectView.vue'
import './styles.css'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: CollectionPage, props: { kind: 'workspace' } },
    {
      path: '/workspaces/:id',
      name: 'workspace',
      component: CollectionPage,
      props: (route) => ({ kind: 'project', workspaceId: route.params.id }),
    },
    { path: '/projects/:id', name: 'project', component: ProjectView, props: true },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
})

createApp(App).use(router).mount('#app')
