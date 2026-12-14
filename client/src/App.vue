<script setup>
import { onMounted } from 'vue'
import LoginView from './LoginView.vue'
import { session, signedIn, startSession } from './session.js'

onMounted(startSession)
</script>

<template>
  <RouterView v-if="session.state === 'ready'" :key="$route.fullPath" />
  <p v-else-if="session.state === 'error'" class="page-message" role="alert">{{ session.error }}</p>
  <LoginView :class="{ 'login-cover': session.state !== 'ready' }" :open="session.loginOpen" :notice="session.loginNotice"
    @signed-in="signedIn" />
</template>
