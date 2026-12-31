import type { RunStatus, SearchFilters } from '#lib/api.ts';
import { parsePace } from '#lib/format.ts';

/** The filter form, in the units shown on screen. Empty fields are null / ''. */
export type FilterForm = {
	minDistanceKm: number | null;
	maxDistanceKm: number | null;
	minGrade: number | null;
	maxGrade: number | null;
	minElevM: number | null;
	maxElevM: number | null;
	categories: number[]; // empty = all
	hideHazardous: boolean;
	komSlowerThan: string; // pace "m:ss" per km
	komFasterThan: string;
	runStatus: RunStatus;
	maxGapPct: number | null;
};

export const emptyFilters = (): FilterForm => ({
	minDistanceKm: null,
	maxDistanceKm: null,
	minGrade: null,
	maxGrade: null,
	minElevM: null,
	maxElevM: null,
	categories: [],
	hideHazardous: true,
	komSlowerThan: '',
	komFasterThan: '',
	runStatus: 'any',
	maxGapPct: null
});

const num = (v: number | null | undefined) => (v == null || Number.isNaN(v) ? null : v);
const km = (v: number | null) => (num(v) == null ? null : v! * 1000);

export function toApiFilters(f: FilterForm): SearchFilters {
	return {
		min_distance_m: km(f.minDistanceKm),
		max_distance_m: km(f.maxDistanceKm),
		min_grade: num(f.minGrade),
		max_grade: num(f.maxGrade),
		min_elev_gain_m: num(f.minElevM),
		max_elev_gain_m: num(f.maxElevM),
		climb_categories: f.categories.length ? f.categories : null,
		hide_hazardous: f.hideHazardous,
		min_kom_pace_s_per_km: parsePace(f.komSlowerThan),
		max_kom_pace_s_per_km: parsePace(f.komFasterThan),
		run_status: f.runStatus,
		max_gap_pct: num(f.maxGapPct)
	};
}

/** Pace fields that are filled but can't be read. */
export function invalidPaces(f: FilterForm): string[] {
	return [f.komSlowerThan, f.komFasterThan].filter((t) => t.trim() && parsePace(t) == null);
}
