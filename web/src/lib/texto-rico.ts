/** Texto puro de uma descrição em HTML (listas, busca, resumos). Só lê: nada é executado. */
export function textoDoHtml(html: string | null | undefined): string {
	if (!html) return '';
	// Fim de bloco vira espaço, senão parágrafos vizinhos grudam.
	const espacado = html.replace(/<\/(p|li|h3|blockquote)>|<br\s*\/?>/gi, ' ');
	const doc = new DOMParser().parseFromString(espacado, 'text/html');
	return (doc.body.textContent ?? '').replace(/\s+/g, ' ').trim();
}
