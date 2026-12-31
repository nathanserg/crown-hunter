<script lang="ts">
	import { onMount } from 'svelte';
	import {
		getSegments,
		getStatus,
		LOGIN_URL,
		logout,
		removeSegment,
		saveTicks,
		type Accuracy,
		type AuthStatus,
		type MissingSegment,
		type Segment,
		type Ticks
	} from '#lib/api.ts';
	import AccuracyPanel from '#lib/components/AccuracyPanel.svelte';
	import LibraryPanel from '#lib/components/LibraryPanel.svelte';
	import ResultsTable from '#lib/components/ResultsTable.svelte';
	import SegmentDetails from '#lib/components/SegmentDetails.svelte';
	import SegmentMap, { type Basemap } from '#lib/components/SegmentMap.svelte';

	const BASEMAP_KEY = 'crown-hunter:basemap';
	let basemap = $state<Basemap>(
		localStorage.getItem(BASEMAP_KEY) === 'satellite' ? 'satellite' : 'map'
	);
	$effect(() => localStorage.setItem(BASEMAP_KEY, basemap));

	let status = $state<AuthStatus | null>(null);
	let segments = $state.raw<Segment[]>([]);
	let missing = $state.raw<MissingSegment[]>([]);
	let accuracy = $state.raw<Accuracy | null>(null);
	let message = $state<string | null>(null); // an error to show
	let selectedId = $state<number | null>(null);
	let hoveredId = $state<number | null>(null);
	let mapView: ReturnType<typeof SegmentMap> | undefined = $state();

	const AUTH_ERRORS: Record<string, string> = {
		access_denied: 'You declined the Strava authorization.',
		missing_scope:
			'CrownHunter needs the "View data about your activities" permission to know your PRs. Connect again and keep every box ticked.',
		bad_state: 'The login took too long or came from another tab. Please try again.'
	};

	// The backend refreshes and deletes data by itself: don't keep showing an old copy
	onMount(() => {
		const timer = setInterval(loadSegments, 10 * 60_000);
		return () => clearInterval(timer);
	});

	onMount(async () => {
		const params = new URLSearchParams(location.search);
		const authError = params.get('auth_error');
		if (authError) {
			message = AUTH_ERRORS[authError] ?? `Strava login failed (${authError}).`;
			history.replaceState(null, '', '/');
		}
		await Promise.all([refreshStatus(), loadSegments()]);
	});

	async function refreshStatus() {
		try {
			status = await getStatus();
		} catch (e) {
			message = `Backend not reachable: ${(e as Error).message}`;
		}
	}

	async function loadSegments() {
		try {
			({ segments, missing, accuracy } = await getSegments());
			if (!segments.some((s) => s.id === selectedId)) selectedId = null;
		} catch (e) {
			message = `Could not load your segments: ${(e as Error).message}`;
		}
	}

	async function disconnect() {
		await logout();
		await Promise.all([refreshStatus(), loadSegments()]);
	}

	async function tick(id: number, ticks: Partial<Ticks>) {
		message = null;
		try {
			await saveTicks(id, ticks);
		} catch (e) {
			message = `Could not save it: ${(e as Error).message}`;
		}
		await loadSegments();
	}

	async function remove(id: number) {
		const name = segments.find((s) => s.id === id)?.name ?? `Segment ${id}`;
		if (!confirm(`Remove “${name}” from your segments?`)) return;
		message = null;
		try {
			await removeSegment(id);
		} catch (e) {
			message = `Could not remove it: ${(e as Error).message}`;
		}
		hoveredId = null;
		await loadSegments();
	}

	function select(id: number, zoom = false) {
		selectedId = id;
		if (zoom) mapView?.focus(id);
	}

	const selected = $derived(segments.find((s) => s.id === selectedId));
	const emptyText = $derived.by(() => {
		if (!missing.length)
			return 'No segments yet. Paste a Strava segment link to add your first one.';
		return status?.connected
			? 'The data of your segments is not loaded yet.'
			: `Connect with Strava to load your segments again (${missing.length} in your list).`;
	});
	const usage = $derived(status?.rate_limit);
</script>

<div class="flex h-screen">
	<!-- Sidebar: account and collection -->
	<aside class="flex w-80 shrink-0 flex-col border-r border-zinc-800 bg-zinc-950">
		<header class="flex items-center gap-2 border-b border-zinc-800 px-4 py-3">
			<img src="/favicon.svg" alt="" class="size-5" />
			<h1 class="text-lg font-semibold tracking-tight">CrownHunter</h1>
		</header>

		<div class="flex-1 space-y-6 overflow-y-auto px-4 py-4">
			<!-- Strava account -->
			{#if status && !status.configured}
				<div
					class="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-200"
				>
					Strava is not set up yet: copy <code>backend/.env.example</code> to
					<code>backend/.env</code>, fill in your client ID and secret, and restart the backend.
				</div>
			{:else if status && !status.connected}
				<a
					href={LOGIN_URL}
					class="block rounded-lg bg-[#fc4c02] px-4 py-2.5 text-center text-sm font-semibold text-white hover:bg-[#e34402]"
				>
					Connect with Strava
				</a>
			{:else if status}
				<div class="flex items-center justify-between text-sm">
					<span class="text-zinc-300">Hi, {status.athlete_name}</span>
					<button
						class="text-xs text-zinc-500 hover:text-zinc-200"
						onclick={disconnect}
						title="Also deletes the Strava data kept here. Your list of segments stays."
					>
						Disconnect
					</button>
				</div>
				<LibraryPanel
					{segments}
					{missing}
					onchange={() => Promise.all([loadSegments(), refreshStatus()])}
					onremove={remove}
				/>
				{#if accuracy && segments.length}
					<AccuracyPanel {accuracy} {segments} onselect={(id) => select(id, true)} />
				{/if}
			{/if}
		</div>

		<footer class="space-y-2 border-t border-zinc-800 px-4 py-3">
			{#if message}
				<p class="text-xs text-rose-400">{message}</p>
			{/if}
			{#if usage}
				<p class="text-[11px] text-zinc-600" title="Strava read limits: per 15 minutes and per day">
					API {usage.used_15min}/{usage.limit_15min} (15 min) · {usage.used_day}/{usage.limit_day} today
				</p>
			{/if}
			<p class="text-[11px] text-zinc-600">Powered by Strava</p>
		</footer>
	</aside>

	<!-- Map on top, table below -->
	<main class="flex min-w-0 flex-1 flex-col">
		<div class="min-h-0 flex-[3]">
			<SegmentMap
				bind:this={mapView}
				{segments}
				{selectedId}
				{hoveredId}
				{basemap}
				onselect={(id) => select(id)}
				onhover={(id) => (hoveredId = id)}
				onbasemap={(b) => (basemap = b)}
			/>
		</div>
		<div class="flex min-h-0 flex-[2] border-t border-zinc-800">
			<div class="min-w-0 flex-1 overflow-auto">
				<ResultsTable
					{segments}
					{selectedId}
					{hoveredId}
					onselect={(id) => select(id, true)}
					onhover={(id) => (hoveredId = id)}
					onremove={(segment) => remove(segment.id)}
					{emptyText}
				/>
			</div>
			{#if selected}
				<SegmentDetails segment={selected} onclose={() => (selectedId = null)} ontick={tick} />
			{/if}
		</div>
	</main>
</div>
