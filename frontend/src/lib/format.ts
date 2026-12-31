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

/** "4:30" or "4" (minutes) -> seconds per km; null when empty or invalid. */
export function parsePace(text: string): number | null {
	const t = text.trim();
	if (!t) return null;
	const match = /^(\d{1,2})(?::(\d{1,2}))?$/.exec(t);
	if (!match) return null;
	const seconds = Number(match[2] ?? 0);
	return seconds < 60 ? Number(match[1]) * 60 + seconds : null;
}

export function formatDistance(metres: number): string {
	return metres < 1000 ? `${Math.round(metres)} m` : `${(metres / 1000).toFixed(2)} km`;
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
