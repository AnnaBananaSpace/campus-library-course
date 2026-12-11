import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const proxy = { '/api': process.env.LIBRARY_API_TARGET || 'http://127.0.0.1:5005' }
export default defineConfig({ plugins: [vue()], server: { proxy }, preview: { proxy } })
