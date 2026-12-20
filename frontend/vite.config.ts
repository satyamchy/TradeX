import tailwind from '@tailwindcss/vite'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
    const env = loadEnv(mode, process.cwd(), 'DEV_')
    return {
        plugins: [tailwind()],
        server: {
            host: env.DEV_HOST || 'localhost',
            port: Number(env.DEV_PORT || 5173),
            strictPort: true,
            proxy: { '/api': { target: env.DEV_API_TARGET || 'http://127.0.0.1:8000', ws: true } },
        },
    }
})
