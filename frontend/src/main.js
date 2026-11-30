import { createApp } from 'vue'
import App from './App.vue'
import router from './router' // Importar router

// Iconos Material Symbols de Google: fuente woff2 local en
// public/fonts/material-symbols/ (100% offline, sin CDN).
import './assets/material-symbols.css'

const app = createApp(App)

app.use(router) // Usar router
app.mount('#app')