<script lang="ts">
	import { stravaSegmentUrl, type Segment } from '#lib/api.ts';
	import {
		climbLabel,
		formatDate,
		formatDistance,
		formatDuration,
		formatElevation,
		formatGap,
		formatGrade,
		formatPace,
		formatChance,
		hasKom,
		verdict
	} from '#lib/format.ts';

	type Props = {
		segments: Segment[];
		emptyText: string;
		selectedId: number | null;
		hoveredId: number | null;
		onselect: (id: number) => void;
		onhover: (id: number | null) => void;
		onremove: (segment: Segment) => void;
	};

	let { segments, emptyText, selectedId, hoveredId, onselect, onhover, onremove }: Props = $props();

	type Column = {
		key: string;
		label: string;
		title?: string;
		value: (s: Segment) => number | string | null;
		show: (s: Segment) => string;
		align?: 'left';
		highestFirst?: boolean; // on the first click
		color?: (s: Segment) => string | undefined;
	};

	const expected = (s: Segment) => s.prediction?.time_s ?? null;

	const columns: Column[] = [
		{
			key: 'name',
			label: 'Segment',
			value: (s) => s.name.toLowerCase(),
			show: (s) => s.name,
			align: 'left'
		},
		{
			key: 'distance',
			label: 'Dist.',
			value: (s) => s.distance_m,
			show: (s) => formatDistance(s.distance_m)
		},
		{
			key: 'grade',
			label: 'Grade',
			value: (s) => s.avg_grade,
			show: (s) => formatGrade(s.avg_grade)
		},
		{
			key: 'elev',
			label: 'Elev.',
			value: (s) => s.elev_gain_m,
			show: (s) => formatElevation(s.elev_gain_m)
		},
		{
			key: 'cat',
			label: 'Cat.',
			value: (s) => s.climb_category,
			show: (s) => climbLabel(s.climb_category)
		},
		{
			key: 'kom',
			label: 'KOM',
			value: (s) => s.kom_time_s,
			show: (s) => formatDuration(s.kom_time_s)
		},
		{
			key: 'pace',
			label: 'KOM pace',
			value: (s) => s.kom_pace_s_per_km,
			show: (s) => formatPace(s.kom_pace_s_per_km)
		},
		{
			key: 'athletes',
			label: 'Athletes',
			title: 'People who ran it',
			value: (s) => s.athlete_count,
			show: (s) => s.athlete_count?.toLocaleString() ?? '–'
		},
		{
			key: 'pr',
			label: 'My PR',
			value: (s) => s.pr_time_s,
			show: (s) => formatDuration(s.pr_time_s)
		},
		{
			key: 'gap',
			label: 'Gap',
			title: 'My PR compared with the KOM',
			value: (s) => s.gap_pct,
			show: (s) => formatGap(s.gap_pct)
		},
		{
			key: 'expected',
			label: 'Expected',
			title: 'The time to expect if you go all-out, from your All-out segments',
			value: expected,
			show: (s) => (s.prediction?.unlike.length ? '~' : '') + formatDuration(expected(s))
		},
		{
			key: 'chance',
			label: 'Chance',
			title: 'Chance of beating the KOM if you go all-out',
			value: (s) => s.prediction?.chance ?? null,
			show: (s) => {
				if (hasKom(s)) return 'Yours';
				const chance = s.prediction?.chance;
				return chance == null ? '–' : `${verdict(chance).text} · ${formatChance(chance)}`;
			},
			color: (s) => {
				if (hasKom(s)) return 'text-amber-400';
				return s.prediction?.chance == null ? undefined : verdict(s.prediction.chance).color;
			},
			highestFirst: true
		},
		{
			key: 'updated',
			label: 'Updated',
			title: 'When the times were last read from Strava',
			value: (s) => s.updated_at,
			show: (s) => formatDate(s.updated_at)
		}
	];

	let sortKey = $state<string | null>(null); // null: as received, last added first
	let ascending = $state(true);

	const sorted = $derived.by(() => {
		const column = columns.find((c) => c.key === sortKey);
		if (!column) return segments;
		return [...segments].sort((a, b) => {
			const va = column.value(a);
			const vb = column.value(b);
			if (va == null) return vb == null ? 0 : 1; // unknown values always last
			if (vb == null) return -1;
			const order = va < vb ? -1 : va > vb ? 1 : 0;
			return ascending ? order : -order;
		});
	});

	function sortBy(key: string) {
		if (sortKey === key) ascending = !ascending;
		else {
			sortKey = key;
			ascending = !columns.find((c) => c.key === key)?.highestFirst;
		}
	}

	// When a segment is picked on the map, bring its row into view
	$effect(() => {
		if (selectedId != null)
			document.getElementById(`segment-${selectedId}`)?.scrollIntoView({ block: 'nearest' });
	});
</script>

{#if segments.length === 0}
	<p class="p-6 text-sm text-zinc-500">
		{emptyText}
	</p>
{:else}
	<table class="w-full text-sm">
		<thead class="sticky top-0 z-10 bg-zinc-900 text-xs text-zinc-400">
			<tr>
				{#each columns as column (column.key)}
					<th
						class={[
							'px-3 py-2 font-medium whitespace-nowrap',
							column.align === 'left' ? 'text-left' : 'text-right'
						]}
						title={column.title}
						aria-sort={sortKey === column.key
							? ascending
								? 'ascending'
								: 'descending'
							: undefined}
					>
						<button class="hover:text-zinc-100" onclick={() => sortBy(column.key)}>
							{column.label}
							{#if sortKey === column.key}{ascending ? '▲' : '▼'}{/if}
						</button>
					</th>
				{/each}
				<th class="px-3 py-2"></th>
			</tr>
		</thead>
		<tbody>
			{#each sorted as seg (seg.id)}
				<tr
					id="segment-{seg.id}"
					class={[
						'cursor-pointer border-b border-zinc-800/60 transition',
						seg.id === selectedId
							? 'bg-amber-400/15'
							: seg.id === hoveredId
								? 'bg-zinc-800/70'
								: 'hover:bg-zinc-800/70'
					]}
					onclick={() => onselect(seg.id)}
					onmouseenter={() => onhover(seg.id)}
					onmouseleave={() => onhover(null)}
				>
					{#each columns as column (column.key)}
						<td
							class={[
								'px-3 py-1.5 whitespace-nowrap tabular-nums',
								column.align === 'left' ? 'max-w-72 truncate text-left' : 'text-right',
								column.key === 'name' && (seg.my_effort_count ?? 0) > 0 && 'text-sky-300',
								column.color?.(seg)
							]}
							title={column.key === 'name'
								? seg.city
									? `${seg.name} · ${seg.city}`
									: seg.name
								: undefined}
						>
							{column.show(seg)}
						</td>
					{/each}
					<td class="px-3 py-1.5 text-right whitespace-nowrap">
						<a
							href={stravaSegmentUrl(seg.id)}
							target="_blank"
							rel="noopener"
							class="text-xs font-medium whitespace-nowrap text-[#fc4c02] hover:underline"
							onclick={(e) => e.stopPropagation()}
						>
							View on Strava
						</a>
						<button
							class="ml-3 text-xs text-zinc-500 hover:text-rose-400"
							aria-label="Remove {seg.name}"
							title="Remove from my segments"
							onclick={(e) => {
								e.stopPropagation();
								onremove(seg);
							}}
						>
							Remove
						</button>
					</td>
				</tr>
			{/each}
		</tbody>
	</table>
{/if}
