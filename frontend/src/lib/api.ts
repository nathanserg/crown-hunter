/** Types and calls for the FastAPI backend (see backend/app/schemas.py). */

export type RateLimit = {
	used_15min: number;
	limit_15min: number;
	used_day: number;
	limit_day: number;
	resets_in_s: number;
};

export type AuthStatus = {
	configured: boolean;
	connected: boolean;
	athlete_name: string | null;
	redirect_uri: string;
	rate_limit: RateLimit;
};

export type RunStatus = 'any' | 'done' | 'not_done';

export type SearchFilters = {
	min_distance_m: number | null;
	max_distance_m: number | null;
	min_grade: number | null;
	max_grade: number | null;
	min_elev_gain_m: number | null;
	max_elev_gain_m: number | null;
	climb_categories: number[] | null;
	hide_hazardous: boolean;
	min_kom_pace_s_per_km: number | null;
	max_kom_pace_s_per_km: number | null;
	run_status: RunStatus;
	max_gap_pct: number | null;
};

export type SearchRequest = {
	lat: number;
	lng: number;
	radius_m: number;
	filters: SearchFilters;
};

export type Segment = {
	id: number;
	name: string;
	city: string | null;
	distance_m: number;
	avg_grade: number;
	max_grade: number | null;
	elev_gain_m: number;
	climb_category: number;
	hazardous: boolean | null;
	start_lat: number;
	start_lng: number;
	polyline: string;
	from_pin_m: number;
	has_details: boolean;
	kom_time_s: number | null;
	kom_pace_s_per_km: number | null;
	effort_count: number | null;
	athlete_count: number | null;
	pr_time_s: number | null;
	pr_date: string | null;
	my_effort_count: number | null;
	gap_pct: number | null;
};

export type SearchResponse = {
	segments: Segment[];
	complete: boolean;
	details_pending: number;
	in_area: number;
	library_size: number;
	api_calls: number;
	rate_limit: RateLimit;
};

export type LibraryStatus = {
	segments: number;
	with_details: number;
	starred: number;
	runs: number;
	runs_imported: number;
	sync_running: boolean;
	sync_phase: string;
	sync_error: string | null;
	sync_waiting_s: number | null;
	rate_limit: RateLimit;
};

export class ApiError extends Error {
	constructor(
		message: string,
		readonly status: number
	) {
		super(message);
	}
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
	const response = await fetch(path, {
		...init,
		headers: { 'Content-Type': 'application/json', ...init?.headers }
	});
	if (!response.ok) {
		const body = await response.json().catch(() => null);
		throw new ApiError(errorMessage(body?.detail, response.status), response.status);
	}
	return response.status === 204 ? (undefined as T) : response.json();
}

function errorMessage(detail: unknown, status: number): string {
	if (typeof detail === 'string') return detail;
	if (Array.isArray(detail)) {
		// FastAPI validation errors: [{ loc: [...], msg: "..." }]
		return detail
			.map((d: { loc?: unknown[]; msg?: string }) => `${d.loc?.at(-1)}: ${d.msg}`)
			.join(', ');
	}
	return `Request failed (${status})`;
}

export const getStatus = () => call<AuthStatus>('/api/auth/status');
export const logout = () => call<void>('/api/auth/logout', { method: 'POST' });
export const getLibrary = () => call<LibraryStatus>('/api/library');
export const startSync = () => call<LibraryStatus>('/api/library/sync', { method: 'POST' });
export const addSegment = (link: string) =>
	call<Segment>('/api/library/segments', { method: 'POST', body: JSON.stringify({ link }) });
export const searchSegments = (request: SearchRequest) =>
	call<SearchResponse>('/api/search', { method: 'POST', body: JSON.stringify(request) });

/** Full page navigation: the backend redirects to Strava's consent page. */
export const LOGIN_URL = '/api/auth/login';

export const stravaSegmentUrl = (id: number) => `https://www.strava.com/segments/${id}`;
