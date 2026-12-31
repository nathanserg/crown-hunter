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
		formatPace
	} from '#lib/format.ts';

	let { segment, onclose }: { segment: Segment; onclose: () => void } = $props();

	const count = (n: number | null) => n?.toLocaleString() ?? '–';

	const myTime = $derived.by(() => {
		if (segment.pr_time_s == null) return 'Not run yet';
		const date = segment.pr_date ? ` (${formatDate(segment.pr_date)})` : '';
		return formatDuration(segment.pr_time_s) + date;
	});

	const gap = $derived.by(() => {
		if (segment.pr_time_s == null || segment.kom_time_s == null) return '–';
		const seconds = segment.pr_time_s - segment.kom_time_s;
		if (seconds <= 0) return 'The KOM is yours';
		return `${formatDuration(seconds)} (${formatGap(segment.gap_pct)})`;
	});

	const rows = $derived([
		['KOM', formatDuration(segment.kom_time_s)],
		['KOM pace', formatPace(segment.kom_pace_s_per_km)],
		['My PR', myTime],
		['To gain', gap],
		['My attempts', count(segment.my_effort_count)],
		['Distance', formatDistance(segment.distance_m)],
		[
			'Average / max grade',
			`${formatGrade(segment.avg_grade)} / ${formatGrade(segment.max_grade)}`
		],
		['Elevation gain', formatElevation(segment.elev_gain_m)],
		['Climb category', climbLabel(segment.climb_category)],
		['Athletes', count(segment.athlete_count)],
		['Total attempts', count(segment.effort_count)]
	]);
</script>

<aside class="w-80 shrink-0 space-y-3 overflow-y-auto border-l border-zinc-800 p-4">
	<header class="flex items-start justify-between gap-2">
		<div>
			<h2 class="text-sm font-semibold">{segment.name}</h2>
			{#if segment.city}<p class="text-xs text-zinc-500">{segment.city}</p>{/if}
		</div>
		<button class="text-zinc-500 hover:text-zinc-200" aria-label="Close" onclick={onclose}>
			✕
		</button>
	</header>

	{#if segment.hazardous}
		<p class="text-xs text-amber-300">Strava marks this segment as hazardous.</p>
	{/if}

	<dl class="space-y-1 text-xs">
		{#each rows as [label, value] (label)}
			<div class="flex justify-between gap-3">
				<dt class="text-zinc-500">{label}</dt>
				<dd class="text-right text-zinc-200 tabular-nums">{value}</dd>
			</div>
		{/each}
	</dl>

	<footer class="flex justify-between text-xs">
		<a
			href={stravaSegmentUrl(segment.id)}
			target="_blank"
			rel="noopener"
			class="font-medium text-[#fc4c02] hover:underline"
		>
			View on Strava
		</a>
		<span class="text-zinc-500">Updated {formatDate(segment.updated_at)}</span>
	</footer>
</aside>
