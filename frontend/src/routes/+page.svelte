<script lang="ts">
	import { onMount } from 'svelte';
	import {
		ApiError,
		getStatus,
		LOGIN_URL,
		logout,
		searchSegments,
		type AuthStatus,
		type SearchResponse,
		type Segment
	} from '#lib/api.ts';
	import FilterPanel from '#lib/components/FilterPanel.svelte';
	import LibraryPanel from '#lib/components/LibraryPanel.svelte';
	import ResultsTable from '#lib/components/ResultsTable.svelte';
	import SegmentMap, { type Basemap } from '#lib/components/SegmentMap.svelte';
	import { emptyFilters, invalidPaces, toApiFilters, type FilterForm } from '#lib/filters.ts';

	// ---- state, remembered between visits
	const STORAGE_KEY = 'crown-hunter:v1';
	type Saved = {
		pin: [number, number] | null;
		radiusKm: number;
		filters: FilterForm;
		basemap: Basemap;
	};
	const saved = loadSaved();

	function loadSaved(): Partial<Saved> {
		try {
			return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '{}');
		} catch {
			return {};
		}
	}

	let pin = $state<[number, number] | null>(saved.pin ?? null);
	let radiusKm = $state(saved.radiusKm ?? 3);
	let filters = $state<FilterForm>({ ...emptyFilters(), ...saved.filters });
	let basemap = $state<Basemap>(saved.basemap ?? 'map');

	$effect(() => {
		const toSave: Saved = { pin, radiusKm, filters, basemap };
		localStorage.setItem(STORAGE_KEY, JSON.stringify(toSave));
	});

	// ---- connection & search
	let status = $state<AuthStatus | null>(null);
	let result = $state<SearchResponse | null>(null);
	let segments = $derived<Segment[]>(result?.segments ?? []);
	let searching = $state(false);
	let message = $state<{ text: string; error?: boolean } | null>(null);
	let selectedId = $state<number | null>(null);
	let hoveredId = $state<number | null>(null);
	let mapView: ReturnType<typeof SegmentMap> | undefined = $state();

	const AUTH_ERRORS: Record<string, string> = {
		access_denied: 'You declined the Strava authorization.',
		missing_scope:
			'CrownHunter needs the "View data about your activities" permission to know your PRs. Connect again and keep every box ticked.',
		bad_state: 'The login took too long or came from another tab. Please try again.'
	};

	onMount(async () => {
		const params = new URLSearchParams(location.search);
		const authError = params.get('auth_error');
		if (authError) {
			message = {
				text: AUTH_ERRORS[authError] ?? `Strava login failed (${authError}).`,
				error: true
			};
			history.replaceState(null, '', '/');
		}
		await refreshStatus();
	});

	async function refreshStatus() {
		try {
			status = await getStatus();
		} catch (e) {
			message = { text: `Backend not reachable: ${(e as Error).message}`, error: true };
		}
	}

	async function search() {
		if (!pin) return;
		const bad = invalidPaces(filters);
		if (bad.length) {
			message = {
				text: `Pace "${bad[0]}" is not valid: write it as min:sec, e.g. 4:30.`,
				error: true
			};
			return;
		}
		searching = true;
		message = null;
		try {
			result = await searchSegments({
				lat: pin[0],
				lng: pin[1],
				radius_m: Math.round(radiusKm * 1000),
				filters: toApiFilters(filters)
			});
			if (status) status.rate_limit = result.rate_limit;
			if (selectedId != null && !segments.some((s) => s.id === selectedId)) selectedId = null;
			if (result.in_area === 0) {
				message = {
					text: 'No segment of your library starts in this area. Star some in the Strava app or website (or paste their links), then sync.'
				};
			} else if (!result.complete) {
				const minutes = Math.ceil(result.rate_limit.resets_in_s / 60);
				message = {
					text: `Strava's rate limit was reached: ${result.details_pending} segments have no KOM data yet. Search again in ${minutes} min to finish — what's already loaded is kept.`
				};
			}
		} catch (e) {
			message = { text: (e as Error).message, error: true };
			if (e instanceof ApiError && e.status === 401) await refreshStatus();
		} finally {
			searching = false;
		}
	}

	async function disconnect() {
		await logout();
		result = null;
		await refreshStatus();
	}

	function select(id: number, zoom = false) {
		selectedId = id;
		if (zoom) mapView?.focus(id);
	}

	const usage = $derived(status?.rate_limit);
</script>

<div class="flex h-screen">
	<!-- Sidebar: account, search area and filters -->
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
					<button class="text-xs text-zinc-500 hover:text-zinc-200" onclick={disconnect}>
						Disconnect
					</button>
				</div>
				<LibraryPanel onchange={() => result && search()} />
			{/if}

			<!-- Search area -->
			<section class="space-y-2">
				<h3 class="text-xs font-semibold tracking-wide text-zinc-500 uppercase">Search area</h3>
				{#if pin}
					<p class="text-xs text-zinc-400">
						Pin at {pin[0].toFixed(4)}, {pin[1].toFixed(4)} ·
						<button
							class="text-zinc-300 underline-offset-2 hover:underline"
							onclick={() => mapView?.showArea()}
						>
							show
						</button>
					</p>
				{:else}
					<p class="text-xs text-amber-300">Click on the map to drop a pin.</p>
				{/if}
				<label class="block space-y-1">
					<span class="flex justify-between text-xs text-zinc-400">
						Radius <span class="text-zinc-200 tabular-nums">{radiusKm.toFixed(1)} km</span>
					</span>
					<input
						type="range"
						min="0.5"
						max="10"
						step="0.5"
						bind:value={radiusKm}
						class="w-full accent-amber-500"
					/>
				</label>
			</section>

			<FilterPanel bind:filters />
		</div>

		<footer class="space-y-2 border-t border-zinc-800 px-4 py-3">
			<button
				class="w-full rounded-lg bg-amber-500 px-4 py-2.5 text-sm font-semibold text-zinc-950 transition hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-40"
				disabled={!pin || searching || !status?.connected}
				onclick={search}
			>
				{#if searching}Searching…{:else if result && !result.complete}Continue search{:else}Search
					segments{/if}
			</button>
			{#if searching}
				<p class="text-xs text-zinc-500">
					Fetching KOM data for new segments can take a little while; after that it's cached.
				</p>
			{/if}
			{#if message}
				<p class={['text-xs', message.error ? 'text-rose-400' : 'text-amber-300']}>
					{message.text}
				</p>
			{/if}
			{#if usage}
				<p class="text-[11px] text-zinc-600" title="Strava read limits: per 15 minutes and per day">
					API {usage.used_15min}/{usage.limit_15min} (15 min) · {usage.used_day}/{usage.limit_day} today
				</p>
			{/if}
			<p class="text-[11px] text-zinc-600">Powered by Strava</p>
		</footer>
	</aside>

	<!-- Map on top, results below -->
	<main class="flex min-w-0 flex-1 flex-col">
		<div class="min-h-0 flex-[3]">
			<SegmentMap
				bind:this={mapView}
				{pin}
				radiusM={radiusKm * 1000}
				{segments}
				{selectedId}
				{hoveredId}
				{basemap}
				onpick={(lat, lng) => (pin = [lat, lng])}
				onselect={(id) => select(id)}
				onhover={(id) => (hoveredId = id)}
				onbasemap={(b) => (basemap = b)}
			/>
		</div>
		<div class="flex min-h-0 flex-[2] flex-col border-t border-zinc-800">
			{#if result}
				<div class="border-b border-zinc-800 px-4 py-2 text-xs text-zinc-400">
					{segments.length} segment{segments.length === 1 ? '' : 's'} match · {result.in_area} in the
					area · {result.library_size.toLocaleString()} in your library
					{#if result.api_calls}· {result.api_calls} Strava calls{:else}· from cache{/if}
				</div>
			{/if}
			<div class="min-h-0 flex-1 overflow-auto">
				<ResultsTable
					{segments}
					{selectedId}
					{hoveredId}
					onselect={(id) => select(id, true)}
					onhover={(id) => (hoveredId = id)}
				/>
			</div>
		</div>
	</main>
</div>
