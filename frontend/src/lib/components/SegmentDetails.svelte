<script lang="ts">
	import { stravaSegmentUrl, type Segment, type Ticks } from '#lib/api.ts';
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
		segment: Segment;
		onclose: () => void;
		ontick: (id: number, ticks: Partial<Ticks>) => void;
	};

	let { segment, onclose, ontick }: Props = $props();

	const ticks: { name: keyof Ticks; label: string; title: string }[] = [
		{
			name: 'all_out',
			label: 'All-out',
			title: 'My PR here was a real effort: use it to tell my level'
		},
		{ name: 'trail', label: 'Trail', title: 'Off-road: slower than the same effort on road' },
		{ name: 'technical', label: 'Technical', title: 'Rocks, roots, tight turns...' }
	];

	const count = (n: number | null) => n?.toLocaleString() ?? '–';

	const myTime = $derived.by(() => {
		if (segment.pr_time_s == null) return 'Not run yet';
		const date = segment.pr_date ? ` (${formatDate(segment.pr_date)})` : '';
		return formatDuration(segment.pr_time_s) + date;
	});

	const gap = $derived.by(() => {
		if (segment.pr_time_s == null || segment.kom_time_s == null) return '–';
		const seconds = segment.pr_time_s - segment.kom_time_s;
		if (hasKom(segment)) return 'The KOM is yours';
		return `${formatDuration(seconds)} (${formatGap(segment.gap_pct)})`;
	});

	const prediction = $derived(segment.prediction);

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

	<div class="flex gap-4 text-xs text-zinc-300">
		{#each ticks as { name, label, title } (name)}
			<label class="flex items-center gap-1.5" {title}>
				<input
					type="checkbox"
					class="rounded border-zinc-700 bg-zinc-900 text-amber-500 disabled:opacity-40"
					checked={segment[name]}
					disabled={name === 'all_out' && segment.pr_time_s == null}
					onchange={(e) => ontick(segment.id, { [name]: e.currentTarget.checked })}
				/>
				{label}
			</label>
		{/each}
	</div>

	{#if prediction}
		<div class="space-y-1 rounded-lg bg-zinc-900 p-3 text-xs">
			<p class="flex justify-between">
				<span class="text-zinc-400">Expected if you go all-out</span>
				<span class="font-semibold tabular-nums">{formatDuration(prediction.time_s)}</span>
			</p>
			<p class="flex justify-between">
				<span class="text-zinc-400">Likely range</span>
				<span class="tabular-nums">
					{formatDuration(prediction.low_s)} to {formatDuration(prediction.high_s)}
				</span>
			</p>
			{#if prediction.chance != null}
				<p class={['font-medium', verdict(prediction.chance).color]}>
					{verdict(prediction.chance).text}: {formatChance(prediction.chance)} chance to beat the KOM
				</p>
			{/if}
			{#if prediction.unlike.length}
				<p class="text-amber-300">
					Less certain: its {prediction.unlike.join(' and ')} is unlike your All-out segments.
				</p>
			{/if}
		</div>
	{:else}
		<p class="text-xs text-zinc-500">
			Tick All-out on segments you ran as hard as you could to see what to expect here.
		</p>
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
