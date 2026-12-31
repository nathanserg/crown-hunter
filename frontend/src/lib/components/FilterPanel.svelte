<script lang="ts">
	import { CLIMB_CATEGORIES, parsePace } from '#lib/format.ts';
	import { emptyFilters, type FilterForm } from '#lib/filters.ts';

	let { filters = $bindable() }: { filters: FilterForm } = $props();

	function toggleCategory(value: number) {
		filters.categories = filters.categories.includes(value)
			? filters.categories.filter((c) => c !== value)
			: [...filters.categories, value];
	}

	const paceInvalid = (text: string) => text.trim() !== '' && parsePace(text) == null;
</script>

<div class="space-y-5">
	<section class="space-y-3">
		<h3 class="text-xs font-semibold tracking-wide text-zinc-500 uppercase">Segment</h3>

		<fieldset class="space-y-1">
			<legend class="text-xs text-zinc-400">
				Distance <span class="text-zinc-600">(km)</span>
			</legend>
			<div class="flex items-center gap-2">
				<input
					class="field py-1.5 text-sm"
					type="number"
					min="0"
					step="0.1"
					placeholder="min"
					bind:value={filters.minDistanceKm}
				/>
				<span class="text-zinc-600">–</span>
				<input
					class="field py-1.5 text-sm"
					type="number"
					min="0"
					step="0.1"
					placeholder="max"
					bind:value={filters.maxDistanceKm}
				/>
			</div>
		</fieldset>

		<fieldset class="space-y-1">
			<legend class="text-xs text-zinc-400">
				Average grade <span class="text-zinc-600">(%)</span>
			</legend>
			<div class="flex items-center gap-2">
				<input
					class="field py-1.5 text-sm"
					type="number"
					step="0.5"
					placeholder="min"
					bind:value={filters.minGrade}
				/>
				<span class="text-zinc-600">–</span>
				<input
					class="field py-1.5 text-sm"
					type="number"
					step="0.5"
					placeholder="max"
					bind:value={filters.maxGrade}
				/>
			</div>
		</fieldset>

		<fieldset class="space-y-1">
			<legend class="text-xs text-zinc-400">
				Elevation gain <span class="text-zinc-600">(m)</span>
			</legend>
			<div class="flex items-center gap-2">
				<input
					class="field py-1.5 text-sm"
					type="number"
					min="0"
					step="5"
					placeholder="min"
					bind:value={filters.minElevM}
				/>
				<span class="text-zinc-600">–</span>
				<input
					class="field py-1.5 text-sm"
					type="number"
					min="0"
					step="5"
					placeholder="max"
					bind:value={filters.maxElevM}
				/>
			</div>
		</fieldset>

		<fieldset class="space-y-1">
			<legend class="text-xs text-zinc-400">
				Climb category <span class="text-zinc-600">(none selected = all)</span>
			</legend>
			<div class="flex gap-1">
				{#each CLIMB_CATEGORIES as cat (cat.value)}
					<button
						type="button"
						class={[
							'flex-1 rounded-lg border py-1 text-xs transition',
							filters.categories.includes(cat.value)
								? 'border-amber-400 bg-amber-400/15 text-amber-300'
								: 'border-zinc-800 text-zinc-400 hover:text-zinc-100'
						]}
						aria-pressed={filters.categories.includes(cat.value)}
						onclick={() => toggleCategory(cat.value)}
					>
						{cat.label}
					</button>
				{/each}
			</div>
		</fieldset>

		<label class="flex items-center gap-2 text-sm text-zinc-300">
			<input
				type="checkbox"
				class="rounded border-zinc-700 bg-zinc-900 text-amber-500"
				bind:checked={filters.hideHazardous}
			/>
			Hide hazardous segments
		</label>
	</section>

	<section class="space-y-3">
		<h3 class="text-xs font-semibold tracking-wide text-zinc-500 uppercase">KOM &amp; me</h3>

		<fieldset class="space-y-1">
			<legend class="text-xs text-zinc-400">
				KOM pace <span class="text-zinc-600">(min:sec per km)</span>
			</legend>
			<div class="flex items-center gap-2">
				<input
					class={['field py-1.5 text-sm', paceInvalid(filters.komSlowerThan) && 'border-rose-500']}
					placeholder="slower than"
					title="Only KOMs slower than this pace, e.g. 3:30"
					bind:value={filters.komSlowerThan}
				/>
				<span class="text-zinc-600">–</span>
				<input
					class={['field py-1.5 text-sm', paceInvalid(filters.komFasterThan) && 'border-rose-500']}
					placeholder="faster than"
					title="Only KOMs faster than this pace"
					bind:value={filters.komFasterThan}
				/>
			</div>
		</fieldset>

		<label class="block space-y-1">
			<span class="text-xs text-zinc-400">Segments I have…</span>
			<select class="field py-1.5 text-sm" bind:value={filters.runStatus}>
				<option value="any">Run or not</option>
				<option value="done">Already run</option>
				<option value="not_done">Never run</option>
			</select>
		</label>

		<label class="block space-y-1">
			<span class="text-xs text-zinc-400">
				My PR at most … slower than the KOM <span class="text-zinc-600">(%)</span>
			</span>
			<input
				class="field py-1.5 text-sm"
				type="number"
				min="0"
				step="1"
				placeholder="e.g. 10"
				bind:value={filters.maxGapPct}
			/>
		</label>
	</section>

	<button
		type="button"
		class="text-xs text-zinc-500 hover:text-zinc-200"
		onclick={() => (filters = emptyFilters())}
	>
		Reset filters
	</button>
</div>
