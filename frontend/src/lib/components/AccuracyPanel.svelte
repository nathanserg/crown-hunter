<script lang="ts">
	import type { Accuracy, Segment } from '#lib/api.ts';
	import { formatDuration } from '#lib/format.ts';

	type Props = { accuracy: Accuracy; segments: Segment[]; onselect: (id: number) => void };

	let { accuracy, segments, onselect }: Props = $props();

	const left = $derived(accuracy.needed - accuracy.references);
	const rows = $derived(
		accuracy.checks.map((check) => ({
			...check,
			segment: segments.find((s) => s.id === check.id)
		}))
	);
	const misfits = $derived(rows.filter((r) => !r.fits));
	const percent = (error: number) => `${Math.round(Math.abs(error) * 100)} %`;
</script>

<section class="space-y-2 text-xs">
	<h3 class="font-semibold tracking-wide text-zinc-500 uppercase">
		My level ({accuracy.references} all-out)
	</h3>
	{#if accuracy.average_error == null}
		<p class="text-zinc-400">
			{#if accuracy.references === 0}
				Select a segment you ran as hard as you could and tick All-out to get predictions. Three to
				five of different lengths and steepness work best.
			{:else}
				Tick All-out on {left} more to check how accurate the predictions are.
			{/if}
		</p>
	{:else}
		<p
			class="text-zinc-300"
			title="Each all-out segment is hidden in turn and predicted from the others"
		>
			Predictions are off by {percent(accuracy.average_error)} on average.
		</p>
		{#if misfits.length}
			<p class="text-amber-300">
				Doesn't fit the others: {misfits.map((r) => r.segment?.name).join(', ')}. Check the Trail
				and Technical ticks, or untick All-out if it wasn't.
			</p>
		{/if}
		<details>
			<summary class="cursor-pointer text-zinc-500 hover:text-zinc-200">Details</summary>
			<table class="mt-1 w-full tabular-nums">
				<thead class="text-zinc-500">
					<tr>
						<th class="text-left font-normal">Segment</th>
						<th class="text-right font-normal">Real</th>
						<th class="text-right font-normal">Predicted</th>
					</tr>
				</thead>
				<tbody>
					{#each rows as row (row.id)}
						<tr class={row.fits ? 'text-zinc-300' : 'text-amber-300'}>
							<td class="max-w-32 truncate">
								<button class="hover:underline" onclick={() => onselect(row.id)}>
									{row.segment?.name}
								</button>
							</td>
							<td class="text-right">{formatDuration(row.segment?.pr_time_s ?? null)}</td>
							<td class="text-right">{formatDuration(row.predicted_s)}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</details>
	{/if}
</section>
