<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import {
		addSegments,
		getLibrary,
		startSync,
		type AddResult,
		type LibraryStatus
	} from '#lib/api.ts';

	let { count, onchange }: { count: number; onchange: () => void } = $props();

	let library = $state<LibraryStatus | null>(null);
	let links = $state('');
	let added = $state<AddResult | null>(null);
	let adding = $state(false);
	let message = $state<string | null>(null); // an error to show
	let timer: ReturnType<typeof setTimeout> | undefined;

	onMount(refresh);
	onDestroy(() => clearTimeout(timer));

	async function refresh() {
		clearTimeout(timer);
		const wasRunning = library?.sync_running;
		try {
			library = await getLibrary();
		} catch (e) {
			message = (e as Error).message;
			return;
		}
		if (library.sync_running) timer = setTimeout(refresh, 4000);
		else if (wasRunning) onchange(); // sync finished: show the new times
	}

	async function sync() {
		message = null;
		try {
			library = await startSync();
			timer = setTimeout(refresh, 1500);
		} catch (e) {
			message = (e as Error).message;
		}
	}

	async function add(event: SubmitEvent) {
		event.preventDefault();
		if (!links.trim()) return;
		adding = true;
		message = null;
		added = null;
		try {
			added = await addSegments(links);
			links = added.failed.map((f) => f.link).join('\n'); // left to fix or retry
		} catch (e) {
			message = (e as Error).message;
		} finally {
			adding = false;
		}
		await refresh();
		onchange();
	}

	function formatWait(seconds: number) {
		const minutes = Math.max(1, Math.ceil(seconds / 60));
		return minutes < 60 ? `${minutes} min` : `${Math.ceil(minutes / 60)} h`;
	}
</script>

<section class="space-y-2">
	<div class="flex items-center justify-between">
		<h3 class="text-xs font-semibold tracking-wide text-zinc-500 uppercase">
			My segments ({count})
		</h3>
		<button
			class="rounded-md border border-zinc-700 px-2 py-0.5 text-xs text-zinc-300 hover:border-zinc-500 hover:text-zinc-100 disabled:opacity-40"
			disabled={!count || library?.sync_running}
			onclick={sync}
			title="Refresh the KOM and my times on every segment"
		>
			{library?.sync_running ? 'Syncing…' : 'Sync with Strava'}
		</button>
	</div>

	{#if library?.sync_running}
		<p class="text-xs text-amber-300">
			{library.sync_done}/{library.sync_total} refreshed.
			{#if library.sync_waiting_s != null}
				Paused by Strava's rate limit, resumes in {formatWait(library.sync_waiting_s)}.
			{/if}
		</p>
		<div class="h-1 overflow-hidden rounded bg-zinc-800">
			<div
				class="h-full bg-amber-500 transition-all"
				style:width="{(library.sync_done / library.sync_total) * 100}%"
			></div>
		</div>
	{:else if library?.sync_error}
		<p class="text-xs text-rose-400">Sync failed: {library.sync_error}</p>
	{/if}
	{#if library?.sync_missing.length}
		<p class="text-xs text-amber-300">
			No longer available on Strava (old data kept): {library.sync_missing.join(', ')}
		</p>
	{/if}

	<form class="space-y-1.5" onsubmit={add}>
		<textarea
			class="field py-1.5 text-xs"
			rows="3"
			placeholder="Paste Strava segment links, one per line"
			aria-label="Strava segment links"
			bind:value={links}
			disabled={adding}></textarea>
		<button
			class="w-full rounded-lg bg-amber-500 px-3 py-1.5 text-sm font-semibold text-zinc-950 hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-40"
			disabled={adding || !links.trim()}
		>
			{adding ? 'Adding…' : 'Add segments'}
		</button>
	</form>
	{#if added}
		{#if added.added.length}
			<p class="text-xs text-emerald-400">Added: {added.added.join(', ')}</p>
		{/if}
		{#if added.duplicates.length}
			<p class="text-xs text-zinc-400">Already there: {added.duplicates.join(', ')}</p>
		{/if}
		{#each added.failed as failure (failure.link)}
			<p class="text-xs break-words text-rose-400">{failure.link}: {failure.reason}</p>
		{/each}
	{/if}
	{#if message}
		<p class="text-xs text-rose-400">{message}</p>
	{/if}
</section>
