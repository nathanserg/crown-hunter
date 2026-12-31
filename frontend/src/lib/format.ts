/** "4:56", "1:02:03" */
export function formatDuration(seconds: number | null): string {
	if (seconds == null) return '–';
	const s = Math.round(seconds);
	const h = Math.floor(s / 3600);
	const m = Math.floor((s % 3600) / 60);
	const ss = String(s % 60).padStart(2, '0');
	return h ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`;
}

/** Seconds per km -> "4:30 /km" */
export function formatPace(secondsPerKm: number | null): string {
	return secondsPerKm == null ? '–' : `${formatDuration(secondsPerKm)} /km`;
}

export function formatDistance(metres: number): string {
	return metres < 1000 ? `${Math.round(metres)} m` : `${(metres / 1000).toFixed(2)} km`;
}

export function formatElevation(metres: number | null): string {
	return metres == null ? '–' : `${Math.round(metres)} m`;
}

/** "9 Dec 2026", from an ISO date or date-time */
export function formatDate(iso: string): string {
	const date = new Date(iso.length === 10 ? `${iso}T00:00` : iso); // a bare date is a local day
	return date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

export function formatGrade(grade: number | null): string {
	return grade == null ? '–' : `${grade.toFixed(1)} %`;
}

export function formatGap(gap: number | null): string {
	return gap == null ? '–' : `${gap >= 0 ? '+' : ''}${gap.toFixed(1)} %`;
}

export const CLIMB_CATEGORIES = [
	{ value: 0, label: 'NC' },
	{ value: 1, label: '4' },
	{ value: 2, label: '3' },
	{ value: 3, label: '2' },
	{ value: 4, label: '1' },
	{ value: 5, label: 'HC' }
];

export const climbLabel = (category: number) =>
	CLIMB_CATEGORIES.find((c) => c.value === category)?.label ?? '?';
