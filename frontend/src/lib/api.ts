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

/** What I say about a segment. All-out: my PR was a real effort, it can tell my level. */
export type Ticks = { all_out: boolean; trail: boolean; technical: boolean };

/** What I can expect on a segment if I go all-out. */
export type Prediction = {
	time_s: number;
	low_s: number;
	high_s: number;
	chance: number | null; // of beating the KOM, 0 to 1. null: no KOM, or it is mine
	unlike: string[]; // how it differs from all my references
};

export type Segment = Ticks & {
	id: number;
	name: string;
	city: string | null;
	distance_m: number;
	avg_grade: number;
	max_grade: number | null;
	elev_gain_m: number | null;
	climb_category: number;
	hazardous: boolean | null;
	polyline: string;
	kom_time_s: number | null;
	kom_pace_s_per_km: number | null;
	effort_count: number | null;
	athlete_count: number | null;
	pr_time_s: number | null;
	pr_date: string | null;
	my_effort_count: number | null;
	updated_at: string;
	gap_pct: number | null;
	prediction: Prediction | null;
};

/** A segment of the collection without Strava data: gone from Strava, or not fetched yet. */
export type MissingSegment = Ticks & { id: number; gone: boolean };

/** How well my all-out segments predict each other. */
export type Accuracy = {
	references: number;
	needed: number; // references needed to be able to check
	average_error: number | null;
	checks: { id: number; predicted_s: number; error: number; fits: boolean }[];
};

export type SegmentList = {
	segments: Segment[];
	missing: MissingSegment[];
	accuracy: Accuracy;
};

export type LibraryStatus = {
	sync_running: boolean;
	sync_done: number;
	sync_total: number;
	sync_error: string | null;
	sync_waiting_s: number | null;
	rate_limit: RateLimit;
};

export type AddResult = {
	added: string[]; // segment names
	duplicates: string[];
	failed: { link: string; reason: string }[];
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
export const getSegments = () => call<SegmentList>('/api/library/segments');
export const startSync = () => call<LibraryStatus>('/api/library/sync', { method: 'POST' });
export const addSegments = (links: string) =>
	call<AddResult>('/api/library/segments', { method: 'POST', body: JSON.stringify({ links }) });
export const removeSegment = (id: number) =>
	call<void>(`/api/library/segments/${id}`, { method: 'DELETE' });

export const saveTicks = (id: number, ticks: Partial<Ticks>) =>
	call<void>(`/api/library/segments/${id}`, { method: 'PATCH', body: JSON.stringify(ticks) });

/** Full page navigation: the backend redirects to Strava's consent page. */
export const LOGIN_URL = '/api/auth/login';

export const stravaSegmentUrl = (id: number) => `https://www.strava.com/segments/${id}`;

/** The link with my ticks at the end, which the backend reads when it is pasted back. */
export function linkWithTicks(s: Ticks & { id: number }): string {
	const ticks = (['all_out', 'trail', 'technical'] as const).filter((name) => s[name]);
	return stravaSegmentUrl(s.id) + (ticks.length ? `#${ticks.join('+')}` : '');
}
