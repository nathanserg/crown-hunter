<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { addSegment, getLibrary, startSync, type LibraryStatus } from '#lib/api.ts';

	let { onchange }: { onchange: () => void } = $props();

	let library = $state<LibraryStatus | null>(null);
	let link = $state('');
	let adding = $state(false);
	let message = $state<{ text: string; error?: boolean } | null>(null);
	let timer: ReturnType<typeof setTimeout> | undefined;

	onMount(refresh);
	onDestroy(() => clearTimeout(timer));

	async function refresh() {
		clearTimeout(timer);
		const wasRunning = library?.sync_running;
		try {
			library = await getLibrary();
		} catch (e) {
			message = { text: (e as Error).message, error: true };
			return;
		}
		if (library.sync_running) timer = setTimeout(refresh, 4000);
		else if (wasRunning) onchange(); // sync finished: new segments to search
	}

	async function sync() {
		message = null;
		try {
			library = await startSync();
			timer = setTimeout(refresh, 1500);
		} catch (e) {
			message = { text: (e as Error).message, error: true };
		}
	}

	async function add(event: SubmitEvent) {
		event.preventDefault();
		if (!link.trim()) return;
		adding = true;
		message = null;
		try {
			const seg = await addSegment(link);
			message = { text: `Added “${seg.name}”.` };
			link = '';
			await refresh();
			onchange();
		} catch (e) {
			message = { text: (e as Error).message, error: true };
		} finally {
			adding = false;
		}
	}

	const minutes = (s: number) => Math.max(1, Math.ceil(s / 60));
</script>

<section class="space-y-2">
	<div class="flex items-center justify-between">
		<h3 class="text-xs font-semibold tracking-wide text-zinc-500 uppercase">Segment library</h3>
		<button
			class="rounded-md border border-zinc-700 px-2 py-0.5 text-xs text-zinc-300 hover:border-zinc-500 hover:text-zinc-100 disabled:opacity-40"
			disabled={library?.sync_running}
			onclick={sync}
			title="Import segments from your new runs and your starred segments"
		>
			{library?.sync_running ? 'Syncing…' : 'Sync with Strava'}
		</button>
	</div>

	{#if library}
		<p class="text-xs text-zinc-400">
			<span class="text-zinc-200">{library.segments.toLocaleString()}</span> running segments ({library.starred}
			starred) · {library.runs_imported.toLocaleString()}/{library.runs.toLocaleString()}
			runs read
		</p>
		{#if library.sync_running}
			<p class="text-xs text-amber-300">
				{library.sync_phase}…
				{#if library.sync_waiting_s != null}
					paused by Strava's rate limit, resumes in {minutes(library.sync_waiting_s)} min.
				{/if}
			</p>
			{#if library.runs > 0}
				<div class="h-1 overflow-hidden rounded bg-zinc-800">
					<div
						class="h-full bg-amber-500 transition-all"
						style:width="{(library.runs_imported / library.runs) * 100}%"
					></div>
				</div>
			{/if}
		{:else if library.sync_error}
			<p class="text-xs text-rose-400">Sync failed: {library.sync_error}</p>
		{:else if library.segments === 0}
			<p class="text-xs text-amber-300">
				Empty for now: click “Sync with Strava” to import the segments of your runs and your starred
				segments.
			</p>
		{/if}
	{/if}

	<form class="flex gap-1.5" onsubmit={add}>
		<input
			class="field py-1.5 text-xs"
			placeholder="Paste a Strava segment link"
			bind:value={link}
			disabled={adding}
		/>
		<button
			class="rounded-lg bg-zinc-800 px-3 text-xs text-zinc-200 hover:bg-zinc-700 disabled:opacity-40"
			disabled={adding || !link.trim()}
		>
			Add
		</button>
	</form>
	{#if message}
		<p class={['text-xs', message.error ? 'text-rose-400' : 'text-emerald-400']}>{message.text}</p>
	{/if}
</section>
