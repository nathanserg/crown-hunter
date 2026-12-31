<script module lang="ts">
	export type Basemap = 'map' | 'satellite';
</script>

<script lang="ts">
	import L from 'leaflet';
	import 'leaflet/dist/leaflet.css';
	import { onMount } from 'svelte';
	import type { Segment } from '#lib/api.ts';
	import { decodePolyline } from '#lib/polyline.ts';

	type Props = {
		pin: [number, number] | null;
		radiusM: number;
		segments: Segment[];
		selectedId: number | null;
		hoveredId: number | null;
		basemap: Basemap;
		onpick: (lat: number, lng: number) => void;
		onselect: (id: number) => void;
		onhover: (id: number | null) => void;
		onbasemap: (basemap: Basemap) => void;
	};

	let {
		pin,
		radiusM,
		segments,
		selectedId,
		hoveredId,
		basemap,
		onpick,
		onselect,
		onhover,
		onbasemap
	}: Props = $props();

	const COLORS = { todo: '#fc4c02', done: '#38bdf8', active: '#facc15' };

	let container: HTMLDivElement;
	let map: L.Map | undefined = $state();
	let segmentLayer: L.LayerGroup;
	let lines = new Map<number, L.Polyline>();

	onMount(() => {
		const m = L.map(container).setView(pin ?? [46.6, 2.4], pin ? 13 : 6);
		const layers: Record<Basemap, L.TileLayer> = {
			map: L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
				maxZoom: 19,
				attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
			}),
			satellite: L.tileLayer(
				'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
				{ maxZoom: 19, attribution: 'Imagery &copy; Esri, Maxar, Earthstar Geographics' }
			)
		};
		layers[basemap].addTo(m);
		L.control.layers({ Map: layers.map, Satellite: layers.satellite }).addTo(m);
		m.on('baselayerchange', (e) => onbasemap(e.name === 'Satellite' ? 'satellite' : 'map'));
		m.on('click', (e) => onpick(e.latlng.lat, e.latlng.lng));
		segmentLayer = L.layerGroup().addTo(m);
		map = m;
		return () => m.remove();
	});

	// Pin and search circle
	$effect(() => {
		if (!map || !pin) return;
		const circle = L.circle(pin, {
			radius: radiusM,
			color: '#f59e0b',
			weight: 1.5,
			fillOpacity: 0.06,
			interactive: false
		}).addTo(map);
		const marker = L.circleMarker(pin, {
			radius: 7,
			color: '#fff',
			weight: 2,
			fillColor: '#f59e0b',
			fillOpacity: 1,
			interactive: false
		}).addTo(map);
		return () => {
			circle.remove();
			marker.remove();
		};
	});

	// Segment lines (rebuilt when the results change)
	$effect(() => {
		if (!map) return;
		segmentLayer.clearLayers();
		lines = new Map();
		for (const seg of segments) {
			if (!seg.polyline) continue; // shape unknown until the details are fetched
			const line = L.polyline(decodePolyline(seg.polyline), {
				weight: 4,
				opacity: 0.9,
				bubblingMouseEvents: false // clicking a segment must not move the pin
			})
				.bindTooltip(seg.name, { sticky: true })
				.on('click', () => onselect(seg.id))
				.on('mouseover', () => onhover(seg.id))
				.on('mouseout', () => onhover(null))
				.addTo(segmentLayer);
			lines.set(seg.id, line);
		}
	});

	// Colours and highlight of the selected / hovered segment (runs after the rebuild above)
	$effect(() => {
		if (map) styleLines(segments, selectedId, hoveredId);
	});

	function styleLines(segs: Segment[], selected: number | null, hovered: number | null) {
		for (const seg of segs) {
			const line = lines.get(seg.id);
			if (!line) continue;
			const active = seg.id === selected || seg.id === hovered;
			const done = (seg.my_effort_count ?? 0) > 0;
			line.setStyle({
				color: active ? COLORS.active : done ? COLORS.done : COLORS.todo,
				weight: active ? 7 : 4
			});
			if (active) line.bringToFront();
		}
	}

	/** Zoom to a segment (called when it is picked in the table). */
	export function focus(id: number) {
		const line = lines.get(id);
		if (map && line) map.fitBounds(line.getBounds(), { padding: [60, 60], maxZoom: 16 });
	}

	/** Zoom to the whole search circle. */
	export function showArea() {
		if (map && pin) map.fitBounds(L.latLng(pin).toBounds(radiusM * 2), { padding: [20, 20] });
	}
</script>

<div class="relative h-full w-full">
	<div bind:this={container} class="h-full w-full"></div>
	<div
		class="pointer-events-none absolute bottom-6 left-2 z-[1000] flex gap-3 rounded-lg bg-zinc-950/80 px-3 py-1.5 text-xs text-zinc-300"
	>
		<span class="flex items-center gap-1.5">
			<span class="h-1 w-4 rounded" style:background={COLORS.todo}></span> Not run yet
		</span>
		<span class="flex items-center gap-1.5">
			<span class="h-1 w-4 rounded" style:background={COLORS.done}></span> Already run
		</span>
	</div>
</div>
