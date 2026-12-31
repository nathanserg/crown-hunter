/** Copy text. The modern API only exists on https and localhost, so on a plain http address
 * (the mini PC) this falls back to copying a hidden text box. */
export async function copyText(text: string): Promise<void> {
	if (navigator.clipboard) return navigator.clipboard.writeText(text);
	const box = document.createElement('textarea');
	box.value = text;
	box.style.position = 'fixed';
	box.style.opacity = '0';
	document.body.append(box);
	box.select();
	const copied = document.execCommand('copy');
	box.remove();
	if (!copied) throw new Error('Your browser refused to copy');
}
