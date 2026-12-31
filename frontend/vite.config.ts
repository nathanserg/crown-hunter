import tailwindcss from '@tailwindcss/vite';
import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';

export default defineConfig({
	plugins: [
		tailwindcss(),
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},
			// Single-page app: every URL serves 200.html. In production FastAPI serves these files.
			adapter: adapter({ fallback: '200.html' })
		})
	],
	server: {
		// During development, API calls (and the Strava login callback) go to the backend.
		proxy: { '/api': 'http://127.0.0.1:8000' }
	}
});
